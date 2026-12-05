#include "channel.h"

#include <stdio.h>
#include <string.h>

static void json_escape(const char *text) {
    const unsigned char *p;
    fputc('"', stdout);
    for (p = (const unsigned char *)text; *p != '\0'; p++) {
        if (*p == '"' || *p == '\\') {
            fputc('\\', stdout);
        }
        if (*p == '\n') {
            fputs("\\n", stdout);
            continue;
        }
        if (*p < 32) {
            continue;
        }
        fputc(*p, stdout);
    }
    fputc('"', stdout);
}

static void print_route(const poteto_route *route) {
    int i;
    printf("{\"status\":");
    json_escape(route->status);
    printf(",\"sendable\":%s,\"chatId\":", route->sendable ? "true" : "false");
    json_escape(route->chat_id);
    printf(",\"titles\":[");
    for (i = 0; i < route->count; i++) {
        if (i > 0) {
            fputc(',', stdout);
        }
        json_escape(route->titles[i]);
    }
    printf("],\"chats\":[");
    for (i = 0; i < route->count; i++) {
        if (i > 0) {
            fputc(',', stdout);
        }
        printf("{\"id\":");
        json_escape(route->ids[i]);
        printf(",\"title\":");
        json_escape(route->titles[i]);
        printf("}");
    }
    printf("]}\n");
}

int main(int argc, char **argv) {
    const char *bot = "";
    const char *chat = "";
    poteto_route route;
    int i;
    for (i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--bot") == 0 && i + 1 < argc) {
            bot = argv[++i];
            continue;
        }
        if (strcmp(argv[i], "--chat") == 0 && i + 1 < argc) {
            chat = argv[++i];
            continue;
        }
        fprintf(stderr, "route: use --bot and optional --chat\n");
        return 2;
    }
    if (bot[0] == '\0') {
        memset(&route, 0, sizeof(route));
        snprintf(route.status, sizeof(route.status), "not_sent");
        print_route(&route);
        return 0;
    }
    if (poteto_channel_resolve(bot, chat, &route) != 0) {
        if (route.status[0] == '\0') {
            snprintf(route.status, sizeof(route.status), "route_failed");
        }
        print_route(&route);
        return 1;
    }
    print_route(&route);
    return 0;
}
