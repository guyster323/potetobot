#include <string.h>

typedef struct {
    const char *character;
    const char *expression;
    int count;
    const char *const *paths;
} poteto_packed_loop_t;

static const char *const k_poteto_idle[] = {"poteto/idle/f00.png", "poteto/idle/f01.png", "poteto/idle/f02.png"};
static const char *const k_poteto_listening[] = {"poteto/listening/f00.png", "poteto/listening/f01.png"};
static const char *const k_poteto_thinking[] = {"poteto/thinking/f00.png", "poteto/thinking/f01.png"};
static const char *const k_poteto_speaking[] = {"poteto/speaking/f00.png", "poteto/speaking/f01.png", "poteto/speaking/f02.png", "poteto/speaking/f03.png"};
static const char *const k_poteto_tilt[] = {"poteto/tilt/f00.png", "poteto/tilt/f01.png", "poteto/tilt/f02.png", "poteto/tilt/f03.png"};
static const char *const k_poteto_breath[] = {"poteto/breath/f00.png"};
static const char *const k_poteto_emphasis[] = {"poteto/emphasis/f00.png", "poteto/emphasis/f01.png", "poteto/emphasis/f02.png"};
static const char *const k_poteto_smile[] = {"poteto/smile/f00.png", "poteto/smile/f01.png", "poteto/smile/f02.png", "poteto/smile/f03.png", "poteto/smile/f04.png"};
static const char *const k_poteto_happy[] = {0};
static const char *const k_poteto_surprised[] = {0};
static const char *const k_poteto_sleepy[] = {0};
static const char *const k_poteto_dizzy[] = {0};
static const char *const k_poteto_wink[] = {0};

static const poteto_packed_loop_t k_loops[] = {
    {"poteto", "idle", 3, k_poteto_idle},
    {"poteto", "listening", 2, k_poteto_listening},
    {"poteto", "thinking", 2, k_poteto_thinking},
    {"poteto", "speaking", 4, k_poteto_speaking},
    {"poteto", "tilt", 4, k_poteto_tilt},
    {"poteto", "breath", 1, k_poteto_breath},
    {"poteto", "emphasis", 3, k_poteto_emphasis},
    {"poteto", "smile", 5, k_poteto_smile},
    {"poteto", "happy", 0, k_poteto_happy},
    {"poteto", "surprised", 0, k_poteto_surprised},
    {"poteto", "sleepy", 0, k_poteto_sleepy},
    {"poteto", "dizzy", 0, k_poteto_dizzy},
    {"poteto", "wink", 0, k_poteto_wink},
};

int poteto_frame_count(const char *character, const char *expression) {
    size_t i;
    for (i = 0; i < sizeof(k_loops) / sizeof(k_loops[0]); i++) {
        if (strcmp(k_loops[i].character, character) == 0 &&
            strcmp(k_loops[i].expression, expression) == 0) {
            return k_loops[i].count;
        }
    }
    return -1;
}

const char *poteto_frame_path(const char *character, const char *expression, int index) {
    size_t i;
    for (i = 0; i < sizeof(k_loops) / sizeof(k_loops[0]); i++) {
        if (strcmp(k_loops[i].character, character) == 0 &&
            strcmp(k_loops[i].expression, expression) == 0) {
            if (index < 0 || index >= k_loops[i].count) {
                return 0;
            }
            return k_loops[i].paths[index];
        }
    }
    return 0;
}
