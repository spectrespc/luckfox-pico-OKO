#include "sd_health.h"

#include <errno.h>
#include <stdio.h>
#include <string.h>

static bool option_list_has_ro(const char *options)
{
    const char *p = options;

    if (!options) return false;
    while (*p) {
        const char *comma = strchr(p, ',');
        size_t len = comma ? (size_t)(comma - p) : strlen(p);
        if (len == 2 && p[0] == 'r' && p[1] == 'o')
            return true;
        if (!comma) break;
        p = comma + 1;
    }
    return false;
}

static bool parse_mount_line(const char *line, bool *readonly)
{
    char device[256], mount[256], type[64], options[256];

    if (!line || sscanf(line, "%255s %255s %63s %255s",
            device, mount, type, options) != 4)
        return false;
    if (strcmp(mount, "/mnt/sdcard"))
        return false;
    if (readonly) *readonly = option_list_has_ro(options);
    return true;
}

bool sd_health_parse_mounts(const char *text, bool *mounted, bool *readonly)
{
    const char *line = text;
    bool found = false, ro = false;

    if (mounted) *mounted = false;
    if (readonly) *readonly = false;
    if (!text) return false;

    while (line && *line) {
        const char *eol = strchr(line, '\n');
        size_t len = eol ? (size_t)(eol - line) : strlen(line);
        char buffer[512];

        if (len >= sizeof(buffer)) len = sizeof(buffer) - 1;
        memcpy(buffer, line, len);
        buffer[len] = '\0';
        if (parse_mount_line(buffer, &ro)) {
            found = true;
            break;
        }
        if (!eol) break;
        line = eol + 1;
    }

    if (mounted) *mounted = found;
    if (readonly) *readonly = found && ro;
    return found;
}

bool sd_health_mount_status(const char *path, bool *mounted, bool *readonly)
{
    FILE *file;
    char line[512];
    bool found = false, ro = false;

    if (mounted) *mounted = false;
    if (readonly) *readonly = false;
    if (!path) return false;

    file = fopen(path, "r");
    if (!file) return false;
    while (fgets(line, sizeof(line), file)) {
        if (parse_mount_line(line, &ro)) {
            found = true;
            break;
        }
    }
    fclose(file);

    if (mounted) *mounted = found;
    if (readonly) *readonly = found && ro;
    return found;
}

const char *sd_health_name(sd_health_t health)
{
    switch (health) {
        case SD_HEALTH_OK: return "ok";
        case SD_HEALTH_READONLY: return "readonly";
        case SD_HEALTH_UNMOUNTED: return "unmounted";
        case SD_HEALTH_UNREADABLE: return "unreadable";
        case SD_HEALTH_UNFORMATTED: return "unformatted";
        case SD_HEALTH_ABSENT: return "absent";
    }
    return "unreadable";
}

sd_health_t sd_health_eval(bool mounted, bool readonly, int present,
    const char *state_error, int probe_errno)
{
    if (mounted) {
        if (readonly) return SD_HEALTH_READONLY;
        if (probe_errno == 0) return SD_HEALTH_OK;
        if (probe_errno > 0) {
            /* A full card is healthy, just full.  EROFS/EACCES/EPERM mean the
             * filesystem is not accepting writes; anything else is an I/O
             * failure we cannot explain away. */
            if (probe_errno == ENOSPC) return SD_HEALTH_OK;
            if (probe_errno == EROFS || probe_errno == EACCES ||
                probe_errno == EPERM)
                return SD_HEALTH_READONLY;
            return SD_HEALTH_UNREADABLE;
        }
        return SD_HEALTH_OK;
    }

    if (state_error && *state_error) {
        if (!strcmp(state_error, "no-sd") ||
            !strcmp(state_error, "no-device") ||
            !strcmp(state_error, "not-sd"))
            return SD_HEALTH_ABSENT;
        if (!strcmp(state_error, "unformatted"))
            return SD_HEALTH_UNFORMATTED;
        if (!strcmp(state_error, "mount-failed") ||
            !strcmp(state_error, "format-failed") ||
            !strcmp(state_error, "verify-failed") ||
            !strcmp(state_error, "no-size") ||
            !strcmp(state_error, "tools-missing"))
            return SD_HEALTH_UNREADABLE;
    }

    if (present == 0) return SD_HEALTH_ABSENT;
    if (present == 1) return SD_HEALTH_UNMOUNTED;
    return SD_HEALTH_UNMOUNTED;
}
