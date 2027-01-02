/*
 * Host test for log_file.c: the fixed syslog whitelist, line-count clamping
 * and the tail byte range for one-shot reads.
 *
 * Run from the repository root:
 *   gcc -std=gnu99 -Wall -Wextra -O2 \
 *       -Iproject/app/divinus/source/src \
 *       project/app/divinus/tests/log_file_test.c \
 *       project/app/divinus/source/src/log_file.c \
 *       -o /tmp/log_file_test && /tmp/log_file_test
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "log_file.h"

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

static void check_tail(const char *data, int lines, const char *want,
    const char *name)
{
    char path[] = "/tmp/oko_log_file_XXXXXX";
    int fd = mkstemp(path);
    check(fd >= 0, "mkstemp");
    if (fd < 0) return;
    FILE *file = fdopen(fd, "w+");
    check(file != NULL, "fdopen");
    if (!file) {
        close(fd);
        unlink(path);
        return;
    }
    fputs(data, file);
    fflush(file);
    long long offset = 0, length = 0;
    check(log_file_tail_seek(file, lines, &offset, &length), name);
    check(fseek(file, (long)offset, SEEK_SET) == 0, "seek to tail");
    char got[512];
    size_t n = fread(got, 1, sizeof(got) - 1, file);
    got[n] = '\0';
    check((long long)n == length, "tail length");
    check(!strcmp(got, want), name);
    fclose(file);
    unlink(path);
}

int main(void)
{
    for (int i = 0; i < LOG_FILE_SOURCE_COUNT; i++) {
        char name[32];
        snprintf(name, sizeof(name), "source %s", log_file_sources[i]);
        const char *path = log_file_path(log_file_sources[i]);
        check(path && !strncmp(path, "/var/log/", 9), name);
    }
    const char *bad[] = {
        "", "/var/log/messages", "../../etc/shadow", "MESSAGES",
        "messages.5", "messages.0", "messages.10", "wtmp", "messages ",
        " messages", "messages;id", "messages$(id)", "*", "..", "."
    };
    for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); i++) {
        char name[64];
        snprintf(name, sizeof(name), "reject %s", bad[i]);
        check(log_file_path(bad[i]) == NULL, name);
    }

    check(log_file_clamp_lines(NULL) == LOG_FILE_DEFAULT_LINES,
        "null lines default");
    check(log_file_clamp_lines("") == LOG_FILE_DEFAULT_LINES,
        "empty lines default");
    check(log_file_clamp_lines("garbage") == LOG_FILE_DEFAULT_LINES,
        "garbage lines default");
    check(log_file_clamp_lines(" 2000") == LOG_FILE_DEFAULT_LINES,
        "leading space default");
    check(log_file_clamp_lines("2000 ") == LOG_FILE_DEFAULT_LINES,
        "trailing space default");
    check(log_file_clamp_lines("-1") == LOG_FILE_DEFAULT_LINES,
        "negative default");
    check(log_file_clamp_lines("+1") == LOG_FILE_DEFAULT_LINES,
        "plus default");
    check(log_file_clamp_lines("0") == 1, "zero clamps to one");
    check(log_file_clamp_lines("0000") == 1, "padded zero clamps to one");
    check(log_file_clamp_lines("0099") == 99, "leading zeros stripped");
    check(log_file_clamp_lines("9999") == 9999, "under max");
    check(log_file_clamp_lines("10000") == 10000, "exact max");
    check(log_file_clamp_lines("10001") == 10000, "over max");
    check(log_file_clamp_lines("99999999999999999999999") == 10000,
        "huge value clamps to max");

    check_tail("a\nb\nc\n", 1, "c\n", "last one line");
    check_tail("a\nb\nc\n", 2, "b\nc\n", "last two lines");
    check_tail("a\nb\nc\n", 99, "a\nb\nc\n", "whole file when lines exceed");
    check_tail("a\nb\nc", 1, "c", "no trailing newline");
    check_tail("", 5, "", "empty file");

    if (failures) {
        fprintf(stderr, "%d failure(s)\n", failures);
        return 1;
    }
    printf("log_file_test: all checks passed\n");
    return 0;
}
