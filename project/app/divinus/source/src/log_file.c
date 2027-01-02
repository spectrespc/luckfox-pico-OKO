#include "log_file.h"

#include <string.h>

const char *const log_file_sources[LOG_FILE_SOURCE_COUNT] = {
    "messages", "messages.1", "messages.2", "messages.3", "messages.4"
};

const char *log_file_path(const char *name) {
    static const char *const paths[LOG_FILE_SOURCE_COUNT] = {
        "/var/log/messages", "/var/log/messages.1",
        "/var/log/messages.2", "/var/log/messages.3",
        "/var/log/messages.4"
    };

    if (!name) return NULL;
    for (int i = 0; i < LOG_FILE_SOURCE_COUNT; i++)
        if (!strcmp(name, log_file_sources[i])) return paths[i];
    return NULL;
}

int log_file_clamp_lines(const char *value) {
    unsigned long lines = 0;

    if (!value || !*value) return LOG_FILE_DEFAULT_LINES;
    for (const char *p = value; *p; p++) {
        if (*p < '0' || *p > '9') return LOG_FILE_DEFAULT_LINES;
        if (lines > 100000UL) {
            lines = LOG_FILE_MAX_LINES;
            continue;
        }
        lines = lines * 10 + (unsigned long)(*p - '0');
    }
    if (lines < 1) return 1;
    if (lines > LOG_FILE_MAX_LINES) return LOG_FILE_MAX_LINES;
    return (int)lines;
}

bool log_file_tail_seek(FILE *file, int lines, long long *offset,
    long long *length) {
    unsigned char buf[4096];
    long long size, pos;
    int seen = 0;

    if (!file || !offset || !length || lines < 1) return false;
    if (fseek(file, 0, SEEK_END) || (size = ftell(file)) < 0) return false;
    if (size == 0) {
        *offset = 0;
        *length = 0;
        return true;
    }

    /* A trailing newline terminates the last line; it is not an extra line. */
    if (fseek(file, size - 1, SEEK_SET)) return false;
    int last = fgetc(file);
    if (last == EOF) return false;
    pos = (last == '\n') ? size - 1 : size;

    while (pos > 0 && seen < lines) {
        long long start = pos > (long long)sizeof(buf) ?
            pos - (long long)sizeof(buf) : 0;
        size_t want = (size_t)(pos - start);
        if (fseek(file, start, SEEK_SET)) return false;
        if (fread(buf, 1, want, file) != want) return false;
        for (long long i = (long long)want - 1; i >= 0; i--) {
            if (buf[i] != '\n') continue;
            if (++seen == lines) {
                *offset = start + i + 1;
                *length = size - *offset;
                return true;
            }
        }
        pos = start;
    }

    *offset = 0;
    *length = size;
    return true;
}
