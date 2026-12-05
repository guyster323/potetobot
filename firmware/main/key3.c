#include "key3.h"

#include "key3_bus.h"
#include "key3_edge.h"
#include "key3_i2s.h"

#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_attr.h"
#include "esp_codec_dev_types.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "es7210_adc.h"

/* Touch already bit-bangs this bus. The IDF I2C driver would take the
   same pins and break bubble scroll. I2S RX is separate and does not
   call bsp_i2c_init. */
#define KEY3_GPIO GPIO_NUM_18
#define BUS_SCL GPIO_NUM_14
#define BUS_SDA GPIO_NUM_15
#define ES7210_ADDR_W 0x80
#define ES7210_ADDR_R 0x81

static const char *TAG = "key3";
static int s_gpio_ready;
static volatile int s_fall;
static poteto_key3_edge s_edge;
static poteto_bus_status s_bus;
static const audio_codec_if_t *s_codec;
static const audio_codec_ctrl_if_t *s_ctrl_ptr;
static unsigned s_seq;
static size_t s_emitted;
static int s_active;
static int s_closing;
static int s_release_note;
static int s_cut_sent;
static int s_done;
static unsigned s_block_utt;
static const char *s_block_reason;
static int s_i2s_bad;
static int s_codec_open;
static int s_i2s_open;
static const char *s_reason;
static poteto_key3_face s_face;
static portMUX_TYPE s_face_mux = portMUX_INITIALIZER_UNLOCKED;

static void gpio_sda(void *ctx, int high) {
    (void)ctx;
    gpio_set_level(BUS_SDA, high);
}

static void gpio_scl(void *ctx, int high) {
    (void)ctx;
    gpio_set_level(BUS_SCL, high);
}

static int gpio_read_sda(void *ctx) {
    (void)ctx;
    return gpio_get_level(BUS_SDA);
}

static int gpio_read_scl(void *ctx) {
    (void)ctx;
    return gpio_get_level(BUS_SCL);
}

static void gpio_delay(void *ctx) {
    (void)ctx;
    esp_rom_delay_us(4);
}

static const poteto_bus_io s_io = {
    .set_sda = gpio_sda,
    .set_scl = gpio_scl,
    .read_sda = gpio_read_sda,
    .read_scl = gpio_read_scl,
    .delay = gpio_delay,
    .ctx = NULL,
};

static void IRAM_ATTR key3_isr(void *arg) {
    (void)arg;
    s_fall = 1;
}

static int ctrl_open(const audio_codec_ctrl_if_t *ctrl, void *cfg, int cfg_size) {
    (void)ctrl;
    (void)cfg;
    (void)cfg_size;
    return ESP_CODEC_DEV_OK;
}

static bool ctrl_is_open(const audio_codec_ctrl_if_t *ctrl) {
    (void)ctrl;
    return true;
}

static int ctrl_read(const audio_codec_ctrl_if_t *ctrl, int reg, int reg_len, void *data, int data_len) {
    uint8_t value = 0;
    (void)ctrl;
    if (data == NULL || reg_len != 1 || data_len < 1) {
        return ESP_CODEC_DEV_INVALID_ARG;
    }
    s_bus = poteto_bus_read_reg(&s_io, ES7210_ADDR_W, (uint8_t)reg, ES7210_ADDR_R, &value);
    if (s_bus != POTETO_BUS_ACK) {
        return ESP_CODEC_DEV_READ_FAIL;
    }
    ((uint8_t *)data)[0] = value;
    return ESP_CODEC_DEV_OK;
}

static int ctrl_write(const audio_codec_ctrl_if_t *ctrl, int reg, int reg_len, void *data, int data_len) {
    uint8_t bytes[3];
    (void)ctrl;
    if (data == NULL || reg_len != 1 || data_len < 1) {
        return ESP_CODEC_DEV_INVALID_ARG;
    }
    bytes[0] = ES7210_ADDR_W;
    bytes[1] = (uint8_t)reg;
    bytes[2] = ((const uint8_t *)data)[0];
    s_bus = poteto_bus_txn(&s_io, bytes, 3);
    if (s_bus != POTETO_BUS_ACK) {
        return ESP_CODEC_DEV_WRITE_FAIL;
    }
    return ESP_CODEC_DEV_OK;
}

static int ctrl_close(const audio_codec_ctrl_if_t *ctrl) {
    (void)ctrl;
    return ESP_CODEC_DEV_OK;
}

static const audio_codec_ctrl_if_t s_ctrl = {
    .open = ctrl_open,
    .is_open = ctrl_is_open,
    .read_reg = ctrl_read,
    .write_reg = ctrl_write,
    .close = ctrl_close,
};

static int open_es7210(void) {
    es7210_codec_cfg_t cfg = {
        .ctrl_if = s_ctrl_ptr,
        .master_mode = false,
        .mic_selected = ES7210_SEL_MIC1 | ES7210_SEL_MIC2,
    };
    esp_codec_dev_sample_info_t fs = {
        .bits_per_sample = 16,
        .channel = 2,
        .channel_mask = 0,
        .sample_rate = 16000,
        .mclk_multiple = 0,
    };
    int sdp = 0;
    int mic1 = 0;
    int mic2 = 0;
    s_bus = POTETO_BUS_ACK;
    if (s_codec == NULL) {
        s_codec = es7210_codec_new(&cfg);
        if (s_codec == NULL) {
            return -1;
        }
    } else if (s_codec->open == NULL || s_codec->open(s_codec, &cfg, (int)sizeof(cfg)) != ESP_CODEC_DEV_OK) {
        return -1;
    }
    if (s_codec->enable == NULL || s_codec->set_fs == NULL || s_codec->set_mic_gain == NULL || s_codec->get_reg == NULL) {
        return -1;
    }
    if (s_codec->enable(s_codec, false) != ESP_CODEC_DEV_OK) {
        return -1;
    }
    if (s_codec->enable(s_codec, true) != ESP_CODEC_DEV_OK) {
        return -1;
    }
    /* Reg 0x11 value 0x60 is 16-bit Philips. Slave set_fs does not rewrite clock regs 0x02 or 0x07. */
    if (s_codec->set_fs(s_codec, &fs) != ESP_CODEC_DEV_OK) {
        return -1;
    }
    if (s_codec->get_reg(s_codec, 0x11, &sdp) != ESP_CODEC_DEV_OK || sdp != 0x60) {
        return -1;
    }
    /* enable() selects the mics from codec->gain. That field stays 0, so the
       +30 dB written by open() is replaced by 0 dB. Write it back afterwards. */
    if (s_codec->set_mic_gain(s_codec, 30.0f) != ESP_CODEC_DEV_OK ||
        s_codec->get_reg(s_codec, 0x43, &mic1) != ESP_CODEC_DEV_OK ||
        s_codec->get_reg(s_codec, 0x44, &mic2) != ESP_CODEC_DEV_OK) {
        return -1;
    }
    ESP_LOGI(TAG, "es7210 gain %02x %02x", mic1, mic2);
    if ((mic1 & 0x1f) != 0x1a || (mic2 & 0x1f) != 0x1a) {
        return -1;
    }
    return 0;
}

static const char *bus_name(poteto_bus_status status) {
    if (status == POTETO_BUS_NACK) {
        return "nack";
    }
    if (status == POTETO_BUS_SDA_STUCK) {
        return "sda";
    }
    if (status == POTETO_BUS_SCL_STUCK) {
        return "scl";
    }
    return "absent";
}

void poteto_key3_init(void) {
    gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << KEY3_GPIO,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_NEGEDGE,
    };
    esp_err_t err;
    s_ctrl_ptr = &s_ctrl;
    s_edge.seen = 0;
    s_edge.level = 1;
    s_edge.armed = 0;
    s_fall = 0;
    gpio_config(&cfg);
    err = gpio_install_isr_service(0);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        ESP_LOGW(TAG, "key3 isr service %d", (int)err);
    }
    err = gpio_isr_handler_add(KEY3_GPIO, key3_isr, NULL);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "key3 isr add %d", (int)err);
    }
    s_gpio_ready = 1;
    ESP_LOGI(TAG, "key3 gpio18 armed");
}

static void pump_capture(poteto_companion *board, poteto_key3_line_fn fn, void *ctx) {
    int rc;
    if (s_block_utt != 0) {
        char drop_line[64];
        if (poteto_aud_drop(s_block_utt, s_block_reason != NULL ? s_block_reason : "repress", drop_line, sizeof(drop_line)) == 0 &&
            fn != NULL && fn(drop_line, ctx) == 0) {
            s_block_utt = 0;
            s_block_reason = NULL;
        }
    }
    if (s_block_utt != 0 || !s_active || s_done) {
        return;
    }
    if (s_release_note) {
        char note[40];
        int n = snprintf(note, sizeof(note), "KEY3 release %u\n", board->voice_utt);
        if (n < 0 || fn == NULL || fn(note, ctx) != 0) {
            return;
        }
        s_release_note = 0;
    }
    rc = poteto_uplink_finish(board, board->voice_utt, s_codec_open, s_i2s_open, &s_reason, &s_emitted, &s_seq,
                              s_closing, &s_cut_sent, &s_done, fn, ctx);
    if (s_closing && rc != 2) {
        s_active = 0;
        s_closing = 0;
        s_reason = NULL;
        s_emitted = 0;
        s_seq = 0;
        s_cut_sent = 0;
        s_done = 0;
    }
}

static void note_face(const poteto_companion *board) {
    poteto_key3_face next;
    next.changed = 1;
    next.uplink = NULL;
    next.uplink_len = 0;
    snprintf(next.expression, sizeof(next.expression), "%s", board->expression);
    taskENTER_CRITICAL(&s_face_mux);
    s_face = next;
    taskEXIT_CRITICAL(&s_face_mux);
}

void poteto_key3_service(poteto_key3_line_fn fn, void *ctx) {
    int level;
    int fell;
    uint8_t chunk[2048];
    size_t chunk_len = 0;
    size_t ignored = 0;
    int changed;
    poteto_companion *board;
    if (!s_gpio_ready) {
        vTaskDelay(pdMS_TO_TICKS(20));
        return;
    }
    gpio_intr_disable(KEY3_GPIO);
    fell = s_fall;
    s_fall = 0;
    gpio_intr_enable(KEY3_GPIO);
    level = gpio_get_level(KEY3_GPIO);
    if (poteto_key3_edge_step(&s_edge, level, fell)) {
        s_i2s_open = poteto_i2s_open() == 0;
        s_codec_open = open_es7210() == 0;
        s_i2s_bad = !(s_i2s_open && s_codec_open);
        if (s_i2s_open && s_codec_open) {
            ESP_LOGI(TAG, "es7210 open");
        } else if (!s_codec_open) {
            ESP_LOGI(TAG, "es7210 %s", bus_name(s_bus));
        } else {
            ESP_LOGI(TAG, "i2s closed");
        }
    }
    board = poteto_companion_board();
    if (level == 0 && !s_i2s_bad && board->overflow == 0) {
        poteto_i2s_read(chunk, sizeof(chunk), &chunk_len);
    } else if (level == 0 && (s_i2s_bad || board->overflow)) {
        size_t discarded = 0;
        poteto_i2s_read(chunk, sizeof(chunk), &discarded);
        chunk_len = 0;
    }
    {
        unsigned previous = board->voice_utt;
        changed = poteto_companion_button(board, level, chunk_len == 0 ? NULL : chunk, chunk_len, NULL, 0, &ignored);
        if (changed && strcmp(board->expression, "listening") == 0) {
            if (s_active && s_block_utt == 0) {
                s_block_utt = previous;
                s_block_reason = "repress";
            }
            s_seq = 0;
            s_emitted = 0;
            s_cut_sent = 0;
            s_done = 0;
            s_reason = NULL;
            s_closing = 0;
            s_release_note = 0;
            s_active = 1;
            note_face(board);
        } else if (changed && strcmp(board->expression, "thinking") == 0) {
            s_closing = 1;
            s_release_note = 1;
            note_face(board);
        } else if (changed) {
            note_face(board);
        }
    }
    pump_capture(board, fn, ctx);
    if (level != 0) {
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}

void poteto_key3_take_face(poteto_key3_face *face) {
    if (face == NULL) {
        return;
    }
    taskENTER_CRITICAL(&s_face_mux);
    *face = s_face;
    s_face.changed = 0;
    taskEXIT_CRITICAL(&s_face_mux);
}
