/*
 * Host test for web_session.c: token creation, idle/absolute expiry, table
 * eviction and the urandom failure path.  Time is injected via the `now`
 * parameter, so no sleeps are needed.
 *
 * Run from the repository root:
 *   gcc -std=gnu99 -Wall -Wextra -O2 \
 *       -Iproject/app/divinus/source/src \
 *       project/app/divinus/tests/web_session_test.c \
 *       project/app/divinus/source/src/web_session.c \
 *       -lpthread -o /tmp/web_session_test && /tmp/web_session_test
 */
#include <stdio.h>
#include <string.h>

#include "web_session.h"

static int failures;

static void check(int condition, const char *name)
{
    if (!condition) {
        fprintf(stderr, "FAIL %s\n", name);
        failures++;
    } else {
        printf("ok %s\n", name);
    }
}

static int is_hex32(const char *s)
{
    if (strlen(s) != WEB_SESSION_TOKEN_CHARS) return 0;
    for (int i = 0; i < WEB_SESSION_TOKEN_CHARS; i++) {
        char c = s[i];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return 0;
    }
    return 1;
}

int main(void)
{
    char t1[64], t2[64], tokens[WEB_SESSION_MAX + 1][64];
    const time_t idle = WEB_SESSION_IDLE_SECONDS;

    web_session_init();
    check(web_session_count() == 0, "empty after init");
    check(web_session_create(1000, t1, sizeof(t1)) && is_hex32(t1),
        "create returns a 32-char hex token");
    check(web_session_valid(t1, 1000), "fresh token is valid");
    check(web_session_valid(t1, 1100), "valid token refreshes last_seen");
    check(web_session_count() == 1, "one active session");

    /* Idle timeout: 12 h after the last use. */
    web_session_init();
    check(web_session_create(1000, t1, sizeof(t1)), "idle setup");
    check(web_session_valid(t1, 1000 + idle - 1), "valid just before idle");
    check(!web_session_valid(t1, 1000 + idle - 1 + idle),
        "expired after idle timeout");
    check(web_session_count() == 0, "expired session removed");

    /* Absolute timeout: 24 h after creation even when used every 11 h. */
    web_session_init();
    check(web_session_create(0, t1, sizeof(t1)), "absolute setup");
    check(web_session_valid(t1, 6 * 3600), "valid at 6h");
    check(web_session_valid(t1, 12 * 3600 - 1), "valid at 12h-1");
    check(web_session_valid(t1, 24 * 3600 - 2), "valid at 24h-2");
    check(web_session_valid(t1, 24 * 3600 - 1), "valid at 24h-1");
    check(!web_session_valid(t1, 24 * 3600), "expired at absolute 24h");
    check(web_session_count() == 0, "absolute-expired session removed");

    /* Table limit and eviction of the oldest session. */
    web_session_init();
    for (int i = 0; i < WEB_SESSION_MAX; i++) {
        char name[48];
        snprintf(name, sizeof(name), "fill session %d", i);
        check(web_session_create(2000 + i, tokens[i], sizeof(tokens[i])),
            name);
    }
    check(web_session_count() == WEB_SESSION_MAX, "table is full");
    check(web_session_create(3000, tokens[WEB_SESSION_MAX],
        sizeof(tokens[WEB_SESSION_MAX])), "N+1 evicts the oldest");
    check(web_session_count() == WEB_SESSION_MAX, "table stays full");
    check(!web_session_valid(tokens[0], 3000), "oldest session evicted");
    check(web_session_valid(tokens[1], 3000), "second session kept");
    check(web_session_valid(tokens[WEB_SESSION_MAX], 3000),
        "new session is valid");

    /* Logout removes exactly one session. */
    check(web_session_remove(tokens[1]), "remove existing session");
    check(!web_session_valid(tokens[1], 3001), "removed token is invalid");
    check(!web_session_remove(tokens[1]), "second remove is false");
    check(web_session_valid(tokens[2], 3001), "other session survives");

    /* Invalidate all (password change). */
    web_session_invalidate_all();
    check(web_session_count() == 0, "invalidate all empties the table");
    check(!web_session_valid(tokens[2], 3001), "invalidated token rejected");

    /* urandom failure: no token is produced and no session is created. */
    web_session_init();
    web_session_set_urandom_path("/nonexistent/oko-urandom");
    strcpy(t1, "unchanged");
    check(!web_session_create(4000, t1, sizeof(t1)),
        "urandom failure refuses session");
    check(!strcmp(t1, "unchanged"), "output buffer untouched on failure");
    check(web_session_count() == 0, "no session created on urandom failure");
    check(!web_session_create(4000, t1, 4), "short buffer refused");
    web_session_set_urandom_path("/dev/urandom");
    check(web_session_create(4000, t2, sizeof(t2)), "urandom restored");

    if (failures) {
        fprintf(stderr, "%d failure(s)\n", failures);
        return 1;
    }
    printf("web_session_test: all checks passed\n");
    return 0;
}
