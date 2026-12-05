#include "channel.h"

#include <stdio.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#endif

static void show(const char *label, int rc, const char *answer) {
    printf("%s %d\n", label, rc);
    printf("%s_answer [%s]\n", label, answer == NULL ? "" : answer);
}

int main(int argc, char **argv) {
    char answer[8192];
    const char *mode = argc > 1 ? argv[1] : "once";
    const char *question = argc > 2 ? argv[2] : "ping";
    int rc;
    answer[0] = '\0';
    if (strcmp(mode, "twice") == 0) {
        rc = poteto_channel_ask(question, answer, sizeof(answer));
        show("rc1", rc, answer);
        answer[0] = '\0';
        rc = poteto_channel_ask(question, answer, sizeof(answer));
        show("rc2", rc, answer);
        return 0;
    }
    if (strcmp(mode, "late") == 0) {
#ifdef _WIN32
        SetEnvironmentVariableA("POTETOBOT_ASK_TIMEOUT_MS", "700");
        SetEnvironmentVariableA("POTETOBOT_FAKE_PHASE", "timeout");
#endif
        rc = poteto_channel_ask(question, answer, sizeof(answer));
        show("rc1", rc, answer);
#ifdef _WIN32
        SetEnvironmentVariableA("POTETOBOT_FAKE_PHASE", "foreign");
#endif
        answer[0] = '\0';
        rc = poteto_channel_ask(question, answer, sizeof(answer));
        show("rc2", rc, answer);
#ifdef _WIN32
        SetEnvironmentVariableA("POTETOBOT_FAKE_PHASE", "same");
#endif
        answer[0] = '\0';
        rc = poteto_channel_ask(question, answer, sizeof(answer));
        show("rc3", rc, answer);
        answer[0] = '\0';
        rc = poteto_channel_ask(question, answer, sizeof(answer));
        show("rc4", rc, answer);
        return 0;
    }
    rc = poteto_channel_ask(question, answer, sizeof(answer));
    show("rc", rc, answer);
    return 0;
}
