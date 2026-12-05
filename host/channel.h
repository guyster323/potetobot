#ifndef POTETO_CHANNEL_H
#define POTETO_CHANNEL_H

#include <stddef.h>
#include <stdint.h>

#define POTETO_ROUTE_MAX 32

/* Decision shared by the text UI and poteto_channel_ask.
   sendable is 1 only for one resolved open chat that is not working.
   status is no_open_session, busy, ambiguous, refused, sendable, or route_failed.
   chats are the open rows the UI can list. A picked id is sendable only when
   it is one of those ids. */
typedef struct poteto_route {
    char status[32];
    int sendable;
    char chat_id[80];
    int count;
    int overflow;
    int picked_open;
    char ids[POTETO_ROUTE_MAX][80];
    char titles[POTETO_ROUTE_MAX][96];
} poteto_route;

int poteto_channel_resolve(const char *bot_id, const char *picked, poteto_route *out);

/* One text line in, that request's final answer out.
   Returns 0 only when the line was submitted to one resolved open chat
   and this call read that request's final answer.
   An empty destination returns -1 and does not send.
   grok_bot returns -1 and does not call Orca.
   No open chat, a busy agent, several open chats, a picked id outside that
   list, a second send, or a timeout returns -1 and does not send again.
   PCM bytes are not a question; poteto_channel_take does not send. */
int poteto_channel_ask(const char *line, char *answer, size_t answer_len);

int poteto_channel_take(const uint8_t *voice, size_t voice_len, char *answer, size_t answer_len);

/* 0 when exactly one inbox row has this request id as both thread_id and
   payload requestId, a non-empty body, and an orca_session_id from_handle.
   Any other row is ignored. Two matches fail closed. */
int poteto_channel_match(const char *inbox_json, const char *request_id, char *answer, size_t answer_len,
                         char *from_handle, size_t from_cap);

#endif
