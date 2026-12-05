#include "bubble_slot.h"
#include "companion.h"
#include "key3_bus.h"
#include "key3_edge.h"
#include "key3_i2s_keep.h"

#include <stdio.h>
#include <string.h>

static int fail(const char *message) {
    fprintf(stderr, "%s\n", message);
    return 1;
}

static int expect_slot(int index, const char *phase, const char *text, const char *message) {
    const char *got_phase = poteto_slots_phase(index);
    const char *got_text = poteto_slots_text(index);
    if (got_phase == NULL || got_text == NULL || strcmp(got_phase, phase) != 0 || strcmp(got_text, text) != 0) {
        fprintf(stderr, "%s (phase=%s text=%s)\n", message, got_phase == NULL ? "?" : got_phase,
                got_text == NULL ? "?" : got_text);
        return 1;
    }
    return 0;
}

static int test_slots(void) {
    poteto_slots_reset();
    if (poteto_slots_push_txt("thinking", "...") != 0 || poteto_slots_push_mic("\xEB\xA7\x88\xEC\x9D\xB4\xED\x81\xAC") != 0 ||
        poteto_slots_push_txt("answer", "\xEA\xB3\xA0\xEA\xB5\xAC\xEB\xA7\x88") != 0) {
        return fail("slot push failed");
    }
    if (poteto_slots_count() != 3) {
        return fail("thinking disappeared around a mic note");
    }
    if (expect_slot(0, "thinking", "...", "thinking slot changed") ||
        expect_slot(1, "mic", "\xEB\xA7\x88\xEC\x9D\xB4\xED\x81\xAC", "mic slot") ||
        expect_slot(2, "answer", "\xEA\xB3\xA0\xEA\xB5\xAC\xEB\xA7\x88", "answer slot")) {
        return 1;
    }
    poteto_slots_reset();
    if (poteto_slots_push_txt("thinking", "...") != 0 || poteto_slots_push_txt("answer", "done") != 0) {
        return fail("txt replace push failed");
    }
    if (poteto_slots_count() != 1 || expect_slot(0, "answer", "done", "adjacent answer should replace thinking")) {
        return 1;
    }
    return 0;
}

typedef struct {
    int sda_out;
    int scl_out;
    int sda_stuck;
    int scl_stuck;
    int bits;
    int ack;
} fake_bus;

static void set_sda(void *ctx, int high) {
    ((fake_bus *)ctx)->sda_out = high ? 1 : 0;
}

static void set_scl(void *ctx, int high) {
    fake_bus *bus = (fake_bus *)ctx;
    int rising = high && !bus->scl_out;
    bus->scl_out = high ? 1 : 0;
    if (rising && !bus->scl_stuck) {
        bus->bits++;
    }
}

static int read_sda(void *ctx) {
    fake_bus *bus = (fake_bus *)ctx;
    if (bus->sda_stuck) {
        return 0;
    }
    if (bus->ack && bus->scl_out && bus->bits > 0 && (bus->bits % 9) == 0) {
        return 0;
    }
    return bus->sda_out;
}

static int read_scl(void *ctx) {
    fake_bus *bus = (fake_bus *)ctx;
    if (bus->scl_stuck) {
        return 0;
    }
    return bus->scl_out;
}

static poteto_bus_status run_bus(int sda_stuck, int scl_stuck, int ack) {
    fake_bus bus = {
        .sda_out = 1,
        .scl_out = 1,
        .sda_stuck = sda_stuck,
        .scl_stuck = scl_stuck,
        .bits = 0,
        .ack = ack,
    };
    poteto_bus_io io = {
        .set_sda = set_sda,
        .set_scl = set_scl,
        .read_sda = read_sda,
        .read_scl = read_scl,
        .delay = NULL,
        .ctx = &bus,
    };
    uint8_t bytes[3] = {0x80, 0x00, 0x41};
    return poteto_bus_txn(&io, bytes, 3);
}

static int test_bus(void) {
    if (run_bus(0, 0, 1) != POTETO_BUS_ACK) {
        return fail("slave ack was not an open");
    }
    if (run_bus(0, 0, 0) != POTETO_BUS_NACK) {
        return fail("address nack was not distinguished");
    }
    if (run_bus(1, 0, 1) != POTETO_BUS_SDA_STUCK) {
        return fail("stuck sda looked like an ack");
    }
    if (run_bus(0, 1, 1) != POTETO_BUS_SCL_STUCK) {
        return fail("stuck scl looked like an ack");
    }
    if (strcmp(poteto_key3_caption(1), "\xEB\xA7\x88\xEC\x9D\xB4\xED\x81\xAC") != 0) {
        return fail("open caption");
    }
    if (strcmp(poteto_key3_caption(0), "\xEB\xA7\x88\xEC\x9D\xB4\xED\x81\xAC \xEC\x97\x86\xEC\x9D\x8C") != 0) {
        return fail("fault caption");
    }
    return 0;
}

static int test_edge(void) {
    poteto_key3_edge st;
    memset(&st, 0, sizeof(st));
    if (poteto_key3_edge_step(&st, 1, 1) != 0) {
        return fail("boot first sample opened");
    }
    memset(&st, 0, sizeof(st));
    if (poteto_key3_edge_step(&st, 0, 1) != 0 || poteto_key3_edge_step(&st, 0, 1) != 0) {
        return fail("boot held sample opened");
    }
    if (poteto_key3_edge_step(&st, 1, 0) != 0) {
        return fail("release after boot hold opened");
    }
    if (poteto_key3_edge_step(&st, 0, 1) != 1) {
        return fail("press after boot hold did not open");
    }
    if (poteto_key3_edge_step(&st, 0, 1) != 0 || poteto_key3_edge_step(&st, 0, 0) != 0) {
        return fail("hold repeated");
    }
    if (poteto_key3_edge_step(&st, 1, 0) != 0 || poteto_key3_edge_step(&st, 0, 1) != 1) {
        return fail("repress did not open once");
    }
    memset(&st, 0, sizeof(st));
    if (poteto_key3_edge_step(&st, 1, 0) != 0) {
        return fail("boot high sample opened");
    }
    if (poteto_key3_edge_step(&st, 1, 1) != 1) {
        return fail("short tap between samples was missed");
    }
    if (poteto_key3_edge_step(&st, 1, 0) != 0) {
        return fail("short tap repeated");
    }
    return 0;
}

static size_t legacy_kept(int ok, int timeout, size_t got) {
    (void)timeout;
    if (!ok) {
        return 0;
    }
    return got;
}

static void fill_pcm(uint8_t *dst, size_t n, size_t at) {
    size_t i;
    for (i = 0; i < n; i++) {
        dst[i] = (uint8_t)((at + i) * 3u + 7u);
    }
}

static int hex_nibble(char ch) {
    if (ch >= '0' && ch <= '9') {
        return ch - '0';
    }
    if (ch >= 'a' && ch <= 'f') {
        return ch - 'a' + 10;
    }
    if (ch >= 'A' && ch <= 'F') {
        return ch - 'A' + 10;
    }
    return -1;
}

static int chunk_matches(const char *line, unsigned utt, unsigned seq, const uint8_t *pcm, size_t n) {
    unsigned got_utt = 0;
    unsigned got_seq = 0;
    unsigned got_n = 0;
    char hex[1400];
    size_t i;
    if (sscanf(line, "AUD v1 %u %u %u %1399s", &got_utt, &got_seq, &got_n, hex) != 4) {
        return fail("aud chunk header");
    }
    if (got_utt != utt || got_seq != seq || got_n != n || strlen(hex) != n * 2) {
        return fail("aud chunk fields");
    }
    for (i = 0; i < n; i++) {
        int hi = hex_nibble(hex[i * 2]);
        int lo = hex_nibble(hex[i * 2 + 1]);
        if (hi < 0 || lo < 0 || (uint8_t)((hi << 4) | lo) != pcm[i]) {
            return fail("aud chunk bytes");
        }
    }
    return 0;
}

static int emit_capture(const poteto_companion *st) {
    char line[1600];
    size_t off = 0;
    unsigned seq = 0;
    unsigned end_utt = 0;
    unsigned end_total = 0;
    unsigned end_count = 0;
    while (off < st->voice_len) {
        size_t n = st->voice_len - off;
        if (n > POTETO_AUD_CHUNK) {
            n = POTETO_AUD_CHUNK;
        }
        if (poteto_aud_chunk(st->voice_utt, seq, st->voice + off, n, line, sizeof(line)) != 0) {
            return fail("aud chunk format");
        }
        if (chunk_matches(line, st->voice_utt, seq, st->voice + off, n)) {
            return 1;
        }
        off += n;
        seq++;
    }
    if (poteto_aud_end(st->voice_utt, st->voice_len, seq, line, sizeof(line)) != 0) {
        return fail("aud end format");
    }
    if (sscanf(line, "AUD v1 %u end %u %u", &end_utt, &end_total, &end_count) != 3) {
        return fail("aud end header");
    }
    if (end_utt != st->voice_utt || end_total != st->voice_len || end_count != seq) {
        return fail("aud end total");
    }
    return 0;
}

static int hold_kept(poteto_companion *st, int ok, int timeout, size_t n, size_t at) {
    uint8_t buf[2048];
    size_t kept = poteto_i2s_kept(ok, timeout, n);
    size_t ignored = 0;
    if (n > sizeof(buf)) {
        return fail("read longer than the service cap");
    }
    fill_pcm(buf, kept, at);
    poteto_companion_button(st, 0, kept == 0 ? NULL : buf, kept, NULL, 0, &ignored);
    return 0;
}

static int test_capture(void) {
    poteto_companion st;
    poteto_companion empty;
    size_t legacy = 0;
    size_t kept = 0;
    size_t before;
    size_t ignored = 0;
    char drop[64];
    int i;
    int changed;
    /* The board log was one full 2048-byte read, then timeouts of 640.
       The old rule kept only the full read. */
    legacy += legacy_kept(1, 0, 2048);
    kept += poteto_i2s_kept(1, 0, 2048);
    for (i = 0; i < 100; i++) {
        legacy += legacy_kept(0, 1, 640);
        kept += poteto_i2s_kept(0, 1, 640);
    }
    if (legacy != 2048 || kept != 2048u + 100u * 640u) {
        return fail("timeout pcm still lost");
    }
    if (poteto_i2s_kept(0, 0, 640) != 0 || poteto_i2s_kept(0, 1, 0) != 0 || poteto_i2s_kept(0, 1, 1) != 0) {
        return fail("failed read kept pcm");
    }
    if (poteto_i2s_kept(0, 1, 641) != 640 || poteto_i2s_kept(1, 0, 2048) != 2048) {
        return fail("pcm length");
    }

    memset(&st, 0, sizeof(st));
    poteto_companion_init(&st);
    if (poteto_companion_button(&st, 1, NULL, 0, NULL, 0, &ignored) != 0 || strcmp(st.expression, "idle") != 0) {
        return fail("boot level changed the face");
    }
    changed = poteto_companion_button(&st, 0, NULL, 0, NULL, 0, &ignored);
    if (changed != 1 || strcmp(st.expression, "listening") != 0 || st.voice_len != 0) {
        return fail("press did not listen");
    }
    /* 124 windows of 20 ms, plus a short tail. 2.49 s at 16 kHz mono s16. */
    for (i = 0; i < 124; i++) {
        if (hold_kept(&st, 0, 1, 640, (size_t)i * 640u)) {
            return 1;
        }
        if (strcmp(st.expression, "listening") != 0) {
            return fail("hold left listening");
        }
    }
    before = st.voice_len;
    if (hold_kept(&st, 0, 0, 640, before) || hold_kept(&st, 0, 1, 0, before)) {
        return 1;
    }
    if (st.voice_len != before) {
        return fail("failed read changed the capture");
    }
    if (hold_kept(&st, 0, 1, 201, before)) {
        return 1;
    }
    if (st.voice_len != 124u * 640u + 200u) {
        return fail("partial reads did not accumulate");
    }
    changed = poteto_companion_button(&st, 1, NULL, 0, NULL, 0, &ignored);
    if (changed != 1 || strcmp(st.expression, "thinking") != 0 || st.voice_len != 124u * 640u + 200u) {
        return fail("release did not finish the capture");
    }
    if (emit_capture(&st)) {
        return 1;
    }
    if (poteto_companion_cue(&st, "CUE v1 1 error\n") != 0 || strcmp(st.expression, "idle") != 0 ||
        st.bubble_set != 1 || strcmp(st.bubble, "error") != 0) {
        return fail("error cue");
    }
    if (poteto_companion_cue(&st, "CUE v1 1 speak next\n") != 0 || strcmp(st.expression, "speaking") != 0 ||
        strcmp(st.bubble, "next") != 0) {
        return fail("speak cue");
    }
    if (poteto_companion_cue(&st, "CUE v1 9 speak nope\n") != 1 || strcmp(st.bubble, "next") != 0 ||
        strcmp(st.expression, "speaking") != 0) {
        return fail("other utterance changed the bubble");
    }

    memset(&empty, 0, sizeof(empty));
    poteto_companion_init(&empty);
    poteto_companion_button(&empty, 1, NULL, 0, NULL, 0, &ignored);
    poteto_companion_button(&empty, 0, NULL, 0, NULL, 0, &ignored);
    if (hold_kept(&empty, 0, 1, 0, 0)) {
        return 1;
    }
    changed = poteto_companion_button(&empty, 1, NULL, 0, NULL, 0, &ignored);
    if (changed != 1 || strcmp(empty.expression, "thinking") != 0 || empty.voice_len != 0) {
        return fail("empty release");
    }
    if (poteto_aud_end(empty.voice_utt, empty.voice_len, 0, drop, sizeof(drop)) == 0) {
        return fail("empty capture produced an end");
    }
    if (poteto_aud_drop(empty.voice_utt, "empty", drop, sizeof(drop)) != 0 || strcmp(drop, "AUD v1 1 drop empty\n") != 0) {
        return fail("empty drop");
    }
    return 0;
}

int main(void) {
    if (test_slots() || test_bus() || test_edge() || test_capture()) {
        return 1;
    }
    printf("key3 ok\n");
    return 0;
}
