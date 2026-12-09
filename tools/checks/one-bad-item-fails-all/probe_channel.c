#include "channel.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *GOOD =
    "{\"from_handle\":\"orca_session_id:new\",\"body\":\"new answer\",\"thread_id\":\"msg_new\","
    "\"payload\":\"{\\\"requestId\\\":\\\"msg_new\\\"}\"}";

static int run(const char *label, const char *other) {
    size_t n = strlen(other) + strlen(GOOD) + 64;
    char *json = malloc(n);
    char ans[8192], from[160];
    int rc;
    if (json == NULL) {
        printf("%s rc=oom\n", label);
        return 2;
    }
    snprintf(json, n, "{\"messages\":[%s,%s]}", other, GOOD);
    rc = poteto_channel_match(json, "msg_new", ans, sizeof ans, from, sizeof from);
    printf("%s rc=%d answer=%s\n", label, rc, rc == 0 ? ans : "");
    free(json);
    return rc;
}

int main(void) {
    char *body = malloc(9001);
    char *big = malloc(9200);
    int rc_base, rc_long, rc_emoji, rc_tid;
    int present = 0;
    if (body == NULL || big == NULL) {
        return 2;
    }
    memset(body, 'x', 9000);
    body[9000] = 0;
    snprintf(big, 9200,
             "{\"from_handle\":\"orca_session_id:old\",\"body\":\"%s\",\"thread_id\":\"msg_old\",\"payload\":\"{}\"}",
             body);
    rc_base = run("baseline",
                  "{\"from_handle\":\"orca_session_id:old\",\"body\":\"old\",\"thread_id\":\"msg_old\",\"payload\":\"{}\"}");
    rc_long = run("body_9000", big);
    rc_emoji = run("emoji_surrogate",
                   "{\"from_handle\":\"orca_session_id:old\",\"body\":\"hi \\ud83d\\ude00\",\"thread_id\":\"msg_old\",\"payload\":\"{}\"}");
    rc_tid = run("thread_id_90",
                 "{\"from_handle\":\"x\",\"body\":\"b\",\"thread_id\":\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\",\"payload\":\"{}\"}");
    free(body);
    free(big);
    if (rc_base != 0) {
        fprintf(stderr, "baseline should match the good row (rc=0), got %d\n", rc_base);
        return 2;
    }
    /* Fixed behavior: skip the bad sibling and still return the good row (rc=0). */
    if (rc_long != 0 || rc_emoji != 0 || rc_tid != 0) {
        present = 1;
    }
    return present ? 1 : 0;
}
