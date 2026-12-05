#include "companion.h"
#include "schedule.h"

#include <stdio.h>
#include <string.h>

static int show(const char *label, const char *expression) {
    char who[16];
    poteto_frame_t frame;

    if (poteto_voice_character(expression, who, sizeof(who)) != 0) {
        fprintf(stderr, "%s missing %s\n", label, expression);
        return 1;
    }
    if (poteto_frame_at(who, expression, 0, &frame) != 0) {
        fprintf(stderr, "%s unresolved %s %s\n", label, who, expression);
        return 1;
    }
    printf("%s %s %s %s\n", label, who, expression, frame.path);
    return 0;
}

int main(void) {
    static const char *core[] = {"idle", "listening", "thinking", "tilt", "speaking"};
    poteto_companion board;
    poteto_frame_t frame;
    char boot[16];
    size_t i;
    char line[64];

    memset(&board, 0, sizeof(board));
    poteto_companion_init(&board);
    if (poteto_voice_character("idle", boot, sizeof(boot)) != 0) {
        fprintf(stderr, "boot face missing\n");
        return 1;
    }
    printf("boot %s idle\n", boot);
    for (i = 0; i < sizeof(core) / sizeof(core[0]); i++) {
        if (show("face", core[i]) != 0) {
            return 1;
        }
    }
    if (poteto_companion_cue(&board, "CUE v1 1 prepare") != 0 || strcmp(board.expression, "tilt") != 0) {
        fprintf(stderr, "prepare did not select tilt\n");
        return 1;
    }
    if (show("cue-prepare", board.expression) != 0) {
        return 1;
    }
    if (poteto_companion_cue(&board, "CUE v1 1 speak answer") != 0 || strcmp(board.expression, "speaking") != 0) {
        fprintf(stderr, "speak did not select speaking\n");
        return 1;
    }
    if (!board.bubble_set || strcmp(board.bubble, "answer") != 0) {
        fprintf(stderr, "speak dropped the answer\n");
        return 1;
    }
    if (show("cue-speak", board.expression) != 0) {
        return 1;
    }
    if (poteto_companion_cue(&board, "CUE v1 1 idle") != 0 || strcmp(board.expression, "idle") != 0) {
        fprintf(stderr, "idle cue failed\n");
        return 1;
    }
    if (!board.bubble_set || strcmp(board.bubble, "answer") != 0) {
        fprintf(stderr, "idle cleared the answer\n");
        return 1;
    }
    if (show("cue-idle", board.expression) != 0) {
        return 1;
    }
    printf("speaking-to-idle %s bubble %s\n", board.expression, board.bubble);
    if (poteto_frame_count(boot, "smile") > 0) {
        snprintf(line, sizeof(line), "SEL v1 %s smile 0", boot);
        if (poteto_apply_line(line, &frame) != 0) {
            fprintf(stderr, "smile was not selectable\n");
            return 1;
        }
        printf("sel-smile %s %s\n", frame.character, frame.path);
    }
    if (poteto_frame_count(boot, "emphasis") > 0) {
        snprintf(line, sizeof(line), "SEL v1 %s emphasis 0", boot);
        if (poteto_apply_line(line, &frame) != 0) {
            fprintf(stderr, "emphasis was not selectable\n");
            return 1;
        }
        printf("sel-emphasis %s %s\n", frame.character, frame.path);
    }
    printf("cue character %s\n", boot);
    return 0;
}
