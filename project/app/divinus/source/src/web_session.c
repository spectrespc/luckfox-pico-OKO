#include "web_session.h"

#include <pthread.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    bool used;
    char token[WEB_SESSION_TOKEN_CHARS + 1];
    time_t created;
    time_t last_seen;
} web_session_entry_t;

static web_session_entry_t sessions[WEB_SESSION_MAX];
static pthread_mutex_t sessions_mutex = PTHREAD_MUTEX_INITIALIZER;
static char urandom_path[128] = "/dev/urandom";

static bool session_expired(const web_session_entry_t *entry, time_t now)
{
    if (!entry->used) return true;
    /* A wall-clock jump backwards must not expire every session. */
    if (now >= entry->last_seen &&
        now - entry->last_seen >= WEB_SESSION_IDLE_SECONDS)
        return true;
    if (now >= entry->created &&
        now - entry->created >= WEB_SESSION_ABSOLUTE_SECONDS)
        return true;
    return false;
}

static void cleanup_expired_locked(time_t now)
{
    for (int i = 0; i < WEB_SESSION_MAX; i++)
        if (sessions[i].used && session_expired(&sessions[i], now))
            memset(&sessions[i], 0, sizeof(sessions[i]));
}

static bool tokens_equal(const char *a, const char *b)
{
    unsigned char diff = 0;
    for (int i = 0; i < WEB_SESSION_TOKEN_CHARS; i++)
        diff |= (unsigned char)a[i] ^ (unsigned char)b[i];
    return diff == 0 && a[WEB_SESSION_TOKEN_CHARS] == '\0' && b[WEB_SESSION_TOKEN_CHARS] == '\0';
}

void web_session_init(void)
{
    pthread_mutex_lock(&sessions_mutex);
    memset(sessions, 0, sizeof(sessions));
    snprintf(urandom_path, sizeof(urandom_path), "%s", "/dev/urandom");
    pthread_mutex_unlock(&sessions_mutex);
}

void web_session_set_urandom_path(const char *path)
{
    pthread_mutex_lock(&sessions_mutex);
    snprintf(urandom_path, sizeof(urandom_path), "%s",
        path && *path ? path : "/dev/urandom");
    pthread_mutex_unlock(&sessions_mutex);
}

static bool read_random(unsigned char *buf, size_t len)
{
    FILE *file = fopen(urandom_path, "rb");
    size_t got;

    if (!file) return false;
    got = fread(buf, 1, len, file);
    fclose(file);
    return got == len;
}

bool web_session_create(time_t now, char *out, size_t out_size)
{
    static const char hex[] = "0123456789abcdef";
    unsigned char raw[WEB_SESSION_TOKEN_BYTES];
    char token[WEB_SESSION_TOKEN_CHARS + 1];
    int slot = -1, oldest = 0;

    if (!out || out_size < sizeof(token)) return false;
    pthread_mutex_lock(&sessions_mutex);
    if (!read_random(raw, sizeof(raw))) {
        pthread_mutex_unlock(&sessions_mutex);
        return false;
    }
    for (size_t i = 0; i < sizeof(raw); i++) {
        token[i * 2] = hex[raw[i] >> 4];
        token[i * 2 + 1] = hex[raw[i] & 0x0f];
    }
    token[WEB_SESSION_TOKEN_CHARS] = '\0';

    cleanup_expired_locked(now);
    for (int i = 0; i < WEB_SESSION_MAX; i++) {
        if (sessions[i].used && tokens_equal(sessions[i].token, token)) {
            pthread_mutex_unlock(&sessions_mutex);
            return false;
        }
        if (!sessions[i].used && slot < 0) slot = i;
    }
    if (slot < 0) {
        /* Table is full: evict the oldest session (smallest created time,
         * then the least recently used one). */
        for (int i = 1; i < WEB_SESSION_MAX; i++) {
            if (sessions[i].created < sessions[oldest].created ||
                (sessions[i].created == sessions[oldest].created &&
                 sessions[i].last_seen < sessions[oldest].last_seen))
                oldest = i;
        }
        slot = oldest;
        memset(&sessions[slot], 0, sizeof(sessions[slot]));
    }
    sessions[slot].used = true;
    memcpy(sessions[slot].token, token, sizeof(token));
    sessions[slot].created = now;
    sessions[slot].last_seen = now;
    memcpy(out, token, sizeof(token));
    pthread_mutex_unlock(&sessions_mutex);
    return true;
}

bool web_session_valid(const char *token, time_t now)
{
    bool ok = false;

    if (!token) return false;
    {
        size_t len = 0;
        while (token[len] && len <= WEB_SESSION_TOKEN_CHARS) len++;
        if (len != WEB_SESSION_TOKEN_CHARS) return false;
    }
    pthread_mutex_lock(&sessions_mutex);
    cleanup_expired_locked(now);
    for (int i = 0; i < WEB_SESSION_MAX; i++) {
        if (!sessions[i].used || !tokens_equal(sessions[i].token, token))
            continue;
        if (now > sessions[i].last_seen) sessions[i].last_seen = now;
        ok = true;
        break;
    }
    pthread_mutex_unlock(&sessions_mutex);
    return ok;
}

bool web_session_remove(const char *token)
{
    bool removed = false;

    if (!token ||!*token) return false;
    pthread_mutex_lock(&sessions_mutex);
    for (int i = 0; i < WEB_SESSION_MAX; i++) {
        if (sessions[i].used && strlen(token) == WEB_SESSION_TOKEN_CHARS &&
            tokens_equal(sessions[i].token, token)) {
            memset(&sessions[i], 0, sizeof(sessions[i]));
            removed = true;
            break;
        }
    }
    pthread_mutex_unlock(&sessions_mutex);
    return removed;
}

void web_session_invalidate_all(void)
{
    pthread_mutex_lock(&sessions_mutex);
    memset(sessions, 0, sizeof(sessions));
    pthread_mutex_unlock(&sessions_mutex);
}

int web_session_count(void)
{
    int count = 0;

    pthread_mutex_lock(&sessions_mutex);
    for (int i = 0; i < WEB_SESSION_MAX; i++)
        if (sessions[i].used) count++;
    pthread_mutex_unlock(&sessions_mutex);
    return count;
}
