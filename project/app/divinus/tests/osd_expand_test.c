/*
 * Host test for region_fill_formatted() in region.c.
 *
 * Covers ordinary text, all OSD placeholders, the 79-character bound (the old
 * strcat() wrote a kilobyte past an 80-byte buffer for repeated $t), and a
 * strftime() format that fails to fill its buffer.
 *
 * Run from the repository root:
 *   gcc -std=gnu99 -Wall -Wextra -Wno-parentheses \
 *       -fsanitize=address -fno-omit-frame-pointer \
 *       -Iproject/app/divinus/source/src \
 *       project/app/divinus/tests/osd_expand_test.c \
 *       project/app/divinus/source/src/region.c \
 *       project/app/divinus/source/src/lib/spng.c \
 *       project/app/divinus/source/src/lib/miniz/miniz.c \
 *       project/app/divinus/source/src/lib/miniz/miniz_tinfl.c \
 *       project/app/divinus/source/src/lib/miniz/miniz_tdef.c \
 *       -o /tmp/osd_expand_test -lm -lpthread && /tmp/osd_expand_test
 */
#include <stdio.h>
#include <string.h>

#include "app_config.h"
#include "hal/globals.h"
#include "region.h"
#include "text.h"

void region_fill_formatted(char *str);

/* What region.c links against, and nothing it does here needs. */
struct AppConfig app_config;
volatile char keepRunning = 0;
hal_platform plat;
float hal_temperature_read(void) { return 42.5f; }
hal_bitmap text_create_rendered(const char *font, double size, const char *text,
    int color, int outline, double thick) {
    hal_bitmap b = {0};
    (void)font; (void)size; (void)text; (void)color; (void)outline; (void)thick;
    return b;
}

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

static void expand(char *buf, size_t size, const char *text)
{
    memset(buf, 0, size);
    strncpy(buf, text, size - 1);
    region_fill_formatted(buf);
}

int main(void)
{
    char buf[80];
    char text[80];

    strcpy(timefmt, DEF_TIMEFMT);

    /* Ordinary text and placeholders */
    expand(buf, sizeof(buf), "Front door");
    check(!strcmp(buf, "Front door"), "ordinary text");
    expand(buf, sizeof(buf), "cost $$5");
    check(!strcmp(buf, "cost $5"), "literal dollar");
    expand(buf, sizeof(buf), "$T C");
    check(!strcmp(buf, "42.5 C"), "temperature");
    expand(buf, sizeof(buf), "$t");
    check(strlen(buf) == 19, "time length");

    /* With the default 19-character format, five $t already wrote past the
       80-byte buffer; a whole OSD text of them wrote a kilobyte. */
    expand(buf, sizeof(buf), "$t$t$t$t$t");
    check(strlen(buf) == 79, "bounded repeated time");
    for (int i = 0; i < 39; i++)
        memcpy(text + 2 * i, "$t", 2);
    text[78] = '\0';
    strcpy(timefmt, "%Y-%m-%d %H:%M:%S %Y-%m-%d %H:%M");
    expand(buf, sizeof(buf), text);
    check(strlen(buf) == 79, "bounded long format");
    strcpy(timefmt, DEF_TIMEFMT);

    /* A format strftime cannot fill expands to nothing, not to garbage */
    strcpy(timefmt, "%Y%Y%Y%Y%Y%Y%Y%Y%Y%Y%Y%Y%Y%Y%Y%Y%Y");
    expand(buf, sizeof(buf), "[$t]");
    check(!strcmp(buf, "[]"), "failed strftime");
    strcpy(timefmt, DEF_TIMEFMT);

    if (failures) {
        fprintf(stderr, "%d check(s) failed\n", failures);
        return 1;
    }
    printf("all OSD expansion tests passed\n");
    return 0;
}
