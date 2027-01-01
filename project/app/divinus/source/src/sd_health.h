#pragma once

#include <stdbool.h>

/* OKO microSD health verdict.  A mounted card that was remounted read-only
 * after a filesystem error still reports the old free space, so the verdict is
 * computed from /proc/mounts and the state file, with an optional write probe,
 * instead of trusting statvfs alone. */
typedef enum {
    SD_HEALTH_OK = 0,
    SD_HEALTH_READONLY,
    SD_HEALTH_UNMOUNTED,
    SD_HEALTH_UNREADABLE,
    SD_HEALTH_UNFORMATTED,
    SD_HEALTH_ABSENT
} sd_health_t;

/* Parse /proc/mounts-style text for /mnt/sdcard.  Returns true when the mount
 * point is present; *readonly is set when its options contain "ro". */
bool sd_health_parse_mounts(const char *text, bool *mounted, bool *readonly);

/* Same as above, reading a file line by line (e.g. /proc/mounts). */
bool sd_health_mount_status(const char *path, bool *mounted, bool *readonly);

/* name: "ok", "readonly", "unmounted", "unreadable", "unformatted", "absent". */
const char *sd_health_name(sd_health_t health);

/* Combine the mount state, /run/oko-sd.state (present: -1 unknown, 0 absent,
 * 1 present; state_error may be NULL) and the write probe:
 *   probe_errno < 0  - probe not requested
 *   probe_errno == 0 - probe succeeded
 *   probe_errno > 0  - probe failed with that errno value */
sd_health_t sd_health_eval(bool mounted, bool readonly, int present,
    const char *state_error, int probe_errno);
