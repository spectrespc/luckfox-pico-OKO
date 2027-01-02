#ifndef LOG_FILE_H
#define LOG_FILE_H

#include <stdbool.h>
#include <stdio.h>

/* Read-only persistent syslog sources: /var/log/messages and its rotated
 * siblings .1-.4.  Only these fixed names are accepted; a request can never
 * spell a path. */
#define LOG_FILE_DEFAULT_LINES 2000
#define LOG_FILE_MAX_LINES 10000
#define LOG_FILE_SOURCE_COUNT 5

extern const char *const log_file_sources[LOG_FILE_SOURCE_COUNT];

/* Maps a whitelisted basename to its absolute path, or NULL. */
const char *log_file_path(const char *name);

/* Folds a request's line count into 1..LOG_FILE_MAX_LINES; an absent or
 * unusable value becomes LOG_FILE_DEFAULT_LINES. */
int log_file_clamp_lines(const char *value);

/* Finds the byte range of the last `lines` lines of an open file. */
bool log_file_tail_seek(FILE *file, int lines, long long *offset,
    long long *length);

#endif /* LOG_FILE_H */
