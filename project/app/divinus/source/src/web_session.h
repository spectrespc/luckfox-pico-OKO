#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <time.h>

/* OKO: in-memory WebUI login sessions (cookie "oko_session").
 * Tokens are 16 random bytes from /dev/urandom printed as 32 lowercase hex
 * characters.  Sessions are short-lived process state: an application restart
 * or /api/refresh drops every session, the browser simply signs in again. */
#define WEB_SESSION_COOKIE_NAME "oko_session"
#define WEB_SESSION_TOKEN_BYTES 16
#define WEB_SESSION_TOKEN_CHARS (WEB_SESSION_TOKEN_BYTES * 2)
#define WEB_SESSION_MAX 8
#define WEB_SESSION_IDLE_SECONDS (12 * 60 * 60)
#define WEB_SESSION_ABSOLUTE_SECONDS (24 * 60 * 60)

/* Reset the table and restore the default random source (/dev/urandom). */
void web_session_init(void);

/* Tests only: point the token generator at another file. */
void web_session_set_urandom_path(const char *path);

/* Create a session at `now`, writing the NUL-terminated 32-char token into
 * `out`.  Returns false on a bad buffer or when the random source fails; a
 * failed call never creates or evicts a session. */
bool web_session_create(time_t now, char *out, size_t out_size);

/* Look up a token, drop expired sessions and refresh the idle clock. */
bool web_session_valid(const char *token, time_t now);

/* Remove one session (logout).  Returns true when the token existed. */
bool web_session_remove(const char *token);

/* Drop every session (password change). */
void web_session_invalidate_all(void);

/* Number of occupied table slots (tests/diagnostics). */
int web_session_count(void);
