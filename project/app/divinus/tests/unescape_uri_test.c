/*
 * Host test for unescape_uri() in hal/tools.c.
 *
 * Covers percent-decoding, the historical '+' rule (a space only after a '%'
 * has been seen), the rejection of decoded control characters (they must not
 * inject a new line into the YAML configuration) and malformed escapes.
 *
 * Run from the repository root:
 *   gcc -std=gnu99 -Wall -Wextra -O2 \
 *       -Iproject/app/divinus/source/src \
 *       project/app/divinus/tests/unescape_uri_test.c \
 *       project/app/divinus/source/src/hal/tools.c \
 *       -o /tmp/unescape_uri_test && /tmp/unescape_uri_test
 */
#include <stdio.h>
#include <string.h>

#include "hal/tools.h"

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

static int unescapes_to(const char *in, const char *expect)
{
    char buf[128];
    strncpy(buf, in, sizeof(buf) - 1);
    buf[sizeof(buf) - 1] = '\0';
    unescape_uri(buf);
    return !strcmp(buf, expect);
}

int main(void)
{
    /* What the web UI sends */
    check(unescapes_to("text=Front%20door", "text=Front door"), "space");
    check(unescapes_to("text=Front+door", "text=Front+door"), "bare plus");
    check(unescapes_to("text=%41+b", "text=A b"), "plus after percent");
    check(unescapes_to("fmt=%25Y-%25m-%25d", "fmt=%Y-%m-%d"), "percent literal");
    check(unescapes_to("dest=udp%3A%2F%2Fhost%3A5600",
        "dest=udp://host:5600"), "URL characters");
    check(unescapes_to("plain", "plain"), "plain");
    check(unescapes_to("", ""), "empty");
    check(unescapes_to("a%20b+%20c", "a b  c"), "mixed escapes");

    /* A decoded control character is dropped: values are saved to the
       configuration a line each, so %0A was a line of the caller's choosing. */
    check(unescapes_to("adc_device=x%0Astream:%0A%20%20enable:%20true",
        "adc_device=xstream:  enable: true"), "newline injection");
    check(unescapes_to("a%0D%0Ab", "ab"), "CRLF dropped");
    check(unescapes_to("a%00b", "ab"), "NUL dropped");
    check(unescapes_to("a%7Fb", "ab"), "DEL dropped");
    check(unescapes_to("a%09b", "ab"), "TAB dropped");

    /* A % without two hex digits is left as it is, and never read past. */
    check(unescapes_to("100%", "100%"), "trailing percent");
    check(unescapes_to("a%2", "a%2"), "short percent");
    check(unescapes_to("a%zzb", "a%zzb"), "non-hex percent");

    /* Bytes >= 0x80 decode as themselves (UTF-8 OSD text). */
    check(unescapes_to("%D0%9A", "\xD0\x9A"), "UTF-8 bytes");

    if (failures) {
        fprintf(stderr, "%d check(s) failed\n", failures);
        return 1;
    }
    printf("all unescape_uri tests passed\n");
    return 0;
}
