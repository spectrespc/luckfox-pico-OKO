/*
 * Host test for base64_decode()/base64_encode() in hal/tools.c.
 *
 * Covers whole groups, padded tails, unpadded tails and the output limit.
 * The ONVIF WS-Security digest depends on the decoder not emitting the
 * leftover bit slot as a whole extra byte.
 *
 * Run from the repository root:
 *   gcc -std=gnu99 -Wall -Wextra -O2 \
 *       -Iproject/app/divinus/source/src \
 *       project/app/divinus/tests/base64_test.c \
 *       project/app/divinus/source/src/hal/tools.c \
 *       -o /tmp/base64_test && /tmp/base64_test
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

static int decode_is(const char *text, const char *expect, int expectLen,
    int maxLen)
{
    char out[64];
    memset(out, 0x55, sizeof(out));
    int len = base64_decode(out, text, maxLen);
    return len == expectLen && !memcmp(out, expect, expectLen);
}

int main(void)
{
    char raw[20], text[32], out[32];
    int len, i;

    check(decode_is("TWFu", "Man", 3, 64), "whole group");
    check(decode_is("TWFuTWFu", "ManMan", 6, 64), "two whole groups");
    check(decode_is("TWE=", "Ma", 2, 64), "two-byte padded tail");
    check(decode_is("TQ==", "M", 1, 64), "one-byte padded tail");
    check(decode_is("TWFuTWE=", "ManMa", 5, 64), "group plus tail");
    check(decode_is("TWFuTQ==", "ManM", 4, 64), "group plus one byte");
    check(decode_is("TWE", "Ma", 2, 64), "two-byte unpadded tail");
    check(decode_is("TQ", "M", 1, 64), "one-byte unpadded tail");
    check(decode_is("TWFuT", "Man", 3, 64), "lone character");
    check(decode_is("", "", 0, 64), "empty");

    /* A 16-byte nonce as sent in a WS-UsernameToken */
    for (i = 0; i < 16; i++) raw[i] = (char)(i * 17 + 3);
    base64_encode(text, raw, 16);
    check(strlen(text) == 24, "16-byte nonce encodes to 24 chars");
    check(base64_decode(out, text, sizeof(out)) == 16, "nonce length");
    check(!memcmp(out, raw, 16), "nonce bytes");

    /* Round trip for every length up to 20 bytes */
    for (len = 0; len <= 20; len++) {
        for (i = 0; i < len; i++) raw[i] = (char)(i * 29 + 7 + len);
        base64_encode(text, raw, len);
        check(base64_decode(out, text, sizeof(out)) == len, "round-trip length");
        check(!memcmp(out, raw, len), "round-trip bytes");
    }

    /* The output limit is kept */
    check(decode_is("TWFuTWFu", "ManMan", 6, 6), "limit exactly");
    check(decode_is("TWFuTWE=", "Man", 3, 3), "limit cuts tail");

    if (failures) {
        fprintf(stderr, "%d check(s) failed\n", failures);
        return 1;
    }
    printf("all base64 tests passed\n");
    return 0;
}
