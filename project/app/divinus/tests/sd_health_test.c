/*
 * Host test for sd_health.c: /proc/mounts parsing (including "ro") and the
 * health verdict table shared by /api/storage and /api/status.
 *
 * Run from the repository root:
 *   gcc -std=gnu99 -Wall -Wextra -O2 \
 *       -Iproject/app/divinus/source/src \
 *       project/app/divinus/tests/sd_health_test.c \
 *       project/app/divinus/source/src/sd_health.c \
 *       -o /tmp/sd_health_test && /tmp/sd_health_test
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "sd_health.h"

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

int main(void)
{
    bool mounted = false, readonly = false;
    const char *mounts_rw =
        "rootfs / rootfs rw 0 0\n"
        "/dev/mmcblk0p1 /mnt/sdcard vfat rw,noatime,uid=1000 0 0\n"
        "/dev/root /oem ext4 ro 0 0\n";
    const char *mounts_ro =
        "rootfs / rootfs rw 0 0\n"
        "/dev/mmcblk0p1 /mnt/sdcard vfat ro,noatime,uid=1000 0 0\n";
    const char *mounts_other =
        "rootfs / rootfs rw 0 0\n"
        "/dev/mmcblk0p1 /mnt/sdcard-backup vfat ro 0 0\n";
    char path[] = "/tmp/oko_sd_mounts_XXXXXX";
    int fd;

    check(sd_health_parse_mounts(mounts_rw, &mounted, &readonly) &&
        mounted && !readonly, "parse rw mount");
    check(sd_health_parse_mounts(mounts_ro, &mounted, &readonly) &&
        mounted && readonly, "parse ro mount");
    check(!sd_health_parse_mounts(mounts_other, &mounted, &readonly) &&
        !mounted && !readonly, "ignore similar mount point");
    check(!sd_health_parse_mounts("", &mounted, &readonly) && !mounted,
        "empty mounts");

    fd = mkstemp(path);
    check(fd >= 0, "mkstemp");
    if (fd >= 0) {
        FILE *file = fdopen(fd, "w");
        fputs(mounts_ro, file);
        fclose(file);
        check(sd_health_mount_status(path, &mounted, &readonly) &&
            mounted && readonly, "mount status from file");
        unlink(path);
    }

    check(sd_health_eval(true, false, 1, NULL, -1) == SD_HEALTH_OK,
        "mounted rw without probe");
    check(sd_health_eval(true, false, 1, NULL, 0) == SD_HEALTH_OK,
        "mounted rw probe ok");
    check(sd_health_eval(true, true, 1, NULL, -1) == SD_HEALTH_READONLY,
        "mounted ro");
    check(sd_health_eval(true, false, 1, NULL, EROFS) == SD_HEALTH_READONLY,
        "probe EROFS");
    check(sd_health_eval(true, false, 1, NULL, EACCES) == SD_HEALTH_READONLY,
        "probe EACCES");
    check(sd_health_eval(true, false, 1, NULL, EIO) == SD_HEALTH_UNREADABLE,
        "probe EIO");
    check(sd_health_eval(true, false, 1, NULL, ENOSPC) == SD_HEALTH_OK,
        "probe ENOSPC stays healthy");

    check(sd_health_eval(false, false, 1, "mount-failed", -1) ==
        SD_HEALTH_UNREADABLE, "mount-failed");
    check(sd_health_eval(false, false, 1, "verify-failed", -1) ==
        SD_HEALTH_UNREADABLE, "verify-failed");
    check(sd_health_eval(false, false, 1, "unformatted", -1) ==
        SD_HEALTH_UNFORMATTED, "unformatted");
    check(sd_health_eval(false, false, 0, "no-sd", -1) == SD_HEALTH_ABSENT,
        "no-sd absent");
    check(sd_health_eval(false, false, 0, NULL, -1) == SD_HEALTH_ABSENT,
        "present=0 absent");
    check(sd_health_eval(false, false, 1, NULL, -1) == SD_HEALTH_UNMOUNTED,
        "present=1 unmounted");
    check(sd_health_eval(false, false, -1, NULL, -1) == SD_HEALTH_UNMOUNTED,
        "unknown defaults to unmounted");
    check(!strcmp(sd_health_name(SD_HEALTH_READONLY), "readonly") &&
        !strcmp(sd_health_name(SD_HEALTH_UNFORMATTED), "unformatted"),
        "health names");

    if (failures) {
        fprintf(stderr, "%d check(s) failed\n", failures);
        return 1;
    }
    printf("all sd_health tests passed\n");
    return 0;
}
