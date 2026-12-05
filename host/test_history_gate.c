#include "bubble_slot.h"
#include "companion.h"

#include <stdio.h>
#include <string.h>

static const char *SEOUL = "서울";

static int fail(const char *message) {
    fprintf(stderr, "%s\n", message);
    return 1;
}

static int expect_slot(int index, const char *text, const char *message) {
    const char *phase = poteto_slots_phase(index);
    const char *got = poteto_slots_text(index);
    if (phase == NULL || got == NULL || strcmp(phase, "answer") != 0 || strcmp(got, text) != 0) {
        fprintf(stderr, "%s (phase=%s text=%s)\n", message, phase == NULL ? "?" : phase, got == NULL ? "?" : got);
        return 1;
    }
    return 0;
}

/* capture_task passes append, then show_companion pushes that text once.
   This is that insert, without the panel. */
static int accept(poteto_companion *st, const char *line) {
    int append = 0;
    int rc = poteto_companion_apply(st, line, &append);
    if (rc == 0 && append) {
        if (poteto_slots_push_txt("answer", st->bubble) != 0) {
            return -2;
        }
    }
    return rc;
}

static void boot(poteto_companion *st) {
    memset(st, 0, sizeof(*st));
    poteto_companion_init(st);
    poteto_slots_reset();
}

static int press(poteto_companion *st, int level) {
    size_t ignored = 0;
    uint8_t uplink[8];
    return poteto_companion_button(st, level, NULL, 0, uplink, sizeof(uplink), &ignored);
}

static int one_utterance(void) {
    poteto_companion st;
    boot(&st);
    if (accept(&st, "CUE v1 1 speak 서울\n") != 0 || poteto_slots_count() != 1 ||
        expect_slot(0, SEOUL, "speak line") || strcmp(st.expression, "speaking") != 0 || st.bubble_set != 1 ||
        strcmp(st.bubble, SEOUL) != 0 || st.bubble_note != 1) {
        return fail("speak did not insert one line");
    }
    if (accept(&st, "CUE v1 1 idle\n") != 0 || poteto_slots_count() != 1 || expect_slot(0, SEOUL, "idle duplicated") ||
        strcmp(st.expression, "idle") != 0 || st.bubble_set != 1 || strcmp(st.bubble, SEOUL) != 0 || st.bubble_note != 0) {
        return fail("idle inserted or cleared the answer");
    }
    printf("speak 1\nidle 1\n");
    return 0;
}

static int next_utterance(void) {
    poteto_companion st;
    boot(&st);
    if (press(&st, 0) != 1 || strcmp(st.expression, "listening") != 0 || st.bubble_set != 0 || poteto_slots_count() != 0) {
        return fail("first key3 inserted history");
    }
    if (press(&st, 1) != 1 || strcmp(st.expression, "thinking") != 0) {
        return fail("release did not think");
    }
    if (accept(&st, "CUE v1 1 speak 서울\n") != 0 || poteto_slots_count() != 1) {
        return fail("first utterance count");
    }
    if (accept(&st, "CUE v1 1 idle\n") != 0 || poteto_slots_count() != 1 || st.bubble_set != 1) {
        return fail("first idle count");
    }
    if (press(&st, 0) != 1 || poteto_slots_count() != 1 || st.bubble_set != 0 || strcmp(st.expression, "listening") != 0) {
        return fail("new key3 inserted history");
    }
    if (accept(&st, "CUE v1 1 speak 다른\n") != 1 || poteto_slots_count() != 1 || expect_slot(0, SEOUL, "late cue wrote") ||
        strcmp(st.expression, "listening") != 0) {
        return fail("late cue changed history");
    }
    if (accept(&st, "CUE v1 speak 또\n") != 1 || poteto_slots_count() != 1) {
        return fail("untagged cue after the second press inserted");
    }
    if (press(&st, 1) != 1) {
        return fail("second release");
    }
    if (accept(&st, "CUE v1 2 speak 서울\n") != 0 || poteto_slots_count() != 2 || expect_slot(0, SEOUL, "first line lost") ||
        expect_slot(1, SEOUL, "same text was not a new line")) {
        return fail("next utterance count");
    }
    if (accept(&st, "CUE v1 2 idle\n") != 0 || poteto_slots_count() != 2 || strcmp(st.expression, "idle") != 0 ||
        st.bubble_set != 1 || strcmp(st.bubble, SEOUL) != 0) {
        return fail("second idle inserted");
    }
    printf("next 2\n");
    return 0;
}

static int prepare_and_error(void) {
    poteto_companion st;
    boot(&st);
    if (accept(&st, "CUE v1 1 speak 서울\n") != 0 || poteto_slots_count() != 1) {
        return fail("prepare setup");
    }
    if (accept(&st, "CUE v1 1 prepare\n") != 0 || poteto_slots_count() != 1 || strcmp(st.expression, "tilt") != 0 ||
        st.bubble_set != 0 || st.bubble_note != 0) {
        return fail("prepare inserted or kept the bubble flag");
    }
    if (accept(&st, "CUE v1 1 idle\n") != 0 || poteto_slots_count() != 1 || strcmp(st.expression, "idle") != 0 ||
        st.bubble_set != 0) {
        return fail("idle after prepare inserted");
    }
    boot(&st);
    if (accept(&st, "CUE v1 speak \n") != -1 || poteto_slots_count() != 0) {
        return fail("empty speak inserted");
    }
    if (accept(&st, "CUE v1 1 error\n") != 0 || poteto_slots_count() != 1 || expect_slot(0, "error", "error line") ||
        strcmp(st.expression, "idle") != 0 || st.bubble_set != 1 || st.bubble_note != 1) {
        return fail("error did not insert one line");
    }
    if (accept(&st, "CUE v1 1 idle\n") != 0 || poteto_slots_count() != 1 || strcmp(st.bubble, "error") != 0 ||
        st.bubble_note != 0) {
        return fail("idle after error inserted");
    }
    if (accept(&st, "CUE v1 1 speak 서울\n") != 0 || poteto_slots_count() != 2 || expect_slot(1, SEOUL, "speak after error")) {
        return fail("speak after error count");
    }
    if (accept(&st, "nope\n") != -1 || poteto_slots_count() != 2) {
        return fail("bad line inserted");
    }
    printf("prepare 1\nerror 1\n");
    return 0;
}

int main(void) {
    if (one_utterance() || next_utterance() || prepare_and_error()) {
        return 1;
    }
    printf("history gate ok\n");
    return 0;
}
