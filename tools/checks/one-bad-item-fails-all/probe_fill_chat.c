/* PB-8 probe: build the Windows-only static fill_chat/collect_open_chats from host/channel.c
   on Linux by compiling channel.c with -D_WIN32 against a tiny <windows.h> stub.
   collect_open_chats and fill_chat are static, so this file #includes channel.c. */
#include "channel.c"

#include <stdio.h>

static int present;

/* want_sibling: the good chat "c2" must survive; -1 marks the baseline. */
static void run(const char *label, const char *json, int want_sibling) {
    poteto_route r;
    int rc, i, found = 0;
    memset(&r, 0, sizeof(r));
    rc = collect_open_chats(json, "", &r);
    for (i = 0; i < r.count && i < POTETO_ROUTE_MAX; i++) {
        if (strcmp(r.ids[i], "c2") == 0) found = 1;
    }
    printf("  %-26s rc=%d open_chats=%d good_sibling_c2=%s\n", label, rc, r.count, found ? "yes" : "no");
    if (want_sibling >= 0 && !(rc == 0 && found)) {
        present = 1;
    }
}

static int baseline_ok(void) {
    poteto_route r;
    memset(&r, 0, sizeof(r));
    return collect_open_chats("{\"chats\":[{\"id\":\"c1\",\"title\":\"a\"},{\"id\":\"c2\",\"title\":\"b\"}]}", "", &r) == 0 &&
           r.count == 2;
}

int main(void) {
    char json[4096], ko31[200] = "", ko32[200] = "";
    int i;
    if (!baseline_ok()) {
        printf("  baseline 2 good            FAILED: two good chats are not both listed\n");
        return 2;
    }
    for (i = 0; i < 31; i++) strcat(ko31, "\xea\xb0\x80");
    for (i = 0; i < 32; i++) strcat(ko32, "\xea\xb0\x80");
    run("baseline 2 good", "{\"chats\":[{\"id\":\"c1\",\"title\":\"a\"},{\"id\":\"c2\",\"title\":\"b\"}]}", -1);
    run("title null", "{\"chats\":[{\"id\":\"c1\",\"title\":null},{\"id\":\"c2\",\"title\":\"b\"}]}", 1);
    snprintf(json, sizeof json, "{\"chats\":[{\"id\":\"c1\",\"title\":\"%s\"},{\"id\":\"c2\",\"title\":\"b\"}]}", ko31);
    run("title 31 hangul (93B)", json, 1);
    snprintf(json, sizeof json, "{\"chats\":[{\"id\":\"c1\",\"title\":\"%s\"},{\"id\":\"c2\",\"title\":\"b\"}]}", ko32);
    run("title 32 hangul (96B)", json, 1);
    run("title emoji surrogate", "{\"chats\":[{\"id\":\"c1\",\"title\":\"\\ud83d\\ude00\"},{\"id\":\"c2\",\"title\":\"b\"}]}", 1);
    return present ? 1 : 0;
}
