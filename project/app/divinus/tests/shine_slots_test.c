/*
 * Host test for MP3 frame lengths produced by lib/shine (bc74d623).
 *
 * Every frame must be as long as its own header says: the header carries the
 * bitrate, sample rate and padding bit.  At 16 and 32 kHz with 48 kbit/s the
 * old slot calculation divided first, got 215.99999999999997 slots and emitted
 * 215-byte frames with a padding bit on every frame.
 *
 * Run from the repository root:
 *   gcc -std=gnu99 -Wall -Wextra -Wno-parentheses \
 *       -Iproject/app/divinus/source/src \
 *       project/app/divinus/tests/shine_slots_test.c \
 *       project/app/divinus/source/src/lib/shine/[a-z]*.c \
 *       -lm -o /tmp/shine_slots_test && /tmp/shine_slots_test
 */
#include <stdio.h>
#include <stdint.h>

#include "lib/shine/layer3.h"

static int failures;

static int frame_length(const unsigned char *frame)
{
    static const int rates1[] = { 44100, 48000, 32000 };
    static const int rates2[] = { 22050, 24000, 16000 };
    static const int rates25[] = { 11025, 12000, 8000 };
    static const int bitrates1[] =
        { 0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320 };
    static const int bitrates2[] =
        { 0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160 };
    int version = (frame[1] >> 3) & 3;
    int bitrate = (frame[2] >> 4) & 15;
    int rate = (frame[2] >> 2) & 3;
    int pad = (frame[2] >> 1) & 1;

    if (frame[0] != 0xFF || (frame[1] & 0xE0) != 0xE0 ||
        bitrate == 0 || bitrate == 15 || rate == 3)
        return -1;
    if (version == 3)
        return 144 * bitrates1[bitrate] * 1000 / rates1[rate] + pad;
    if (version == 2)
        return 72 * bitrates2[bitrate] * 1000 / rates2[rate] + pad;
    return 72 * bitrates2[bitrate] * 1000 / rates25[rate] + pad;
}

static void check_config(int samplerate, int bitrate)
{
    shine_config_t config = { 0 };
    int16_t pcm[SHINE_MAX_SAMPLES] = { 0 };
    int written, i, frames = 0;
    int before = failures;

    config.wave.channels = PCM_MONO;
    config.wave.samplerate = samplerate;
    config.mpeg.mode = MONO;
    config.mpeg.bitr = bitrate;

    shine_t enc = shine_initialise(&config);
    if (!enc) {
        fprintf(stderr, "FAIL %d Hz %d kbit/s: shine_initialise returned NULL\n",
            samplerate, bitrate);
        failures++;
        return;
    }

    for (i = 0; i < 40; i++) {
        unsigned char *frame =
            shine_encode_buffer_interleaved(enc, pcm, &written);
        if (!frame || written < 4) continue;
        frames++;
        if (frame_length(frame) != written) {
            fprintf(stderr,
                "FAIL %d Hz %d kbit/s: header says %d bytes, frame has %d\n",
                samplerate, bitrate, frame_length(frame), written);
            failures++;
            break;
        }
    }
    if (!frames) {
        fprintf(stderr, "FAIL %d Hz %d kbit/s: no frames encoded\n",
            samplerate, bitrate);
        failures++;
    } else if (failures == before) {
        printf("ok %d Hz %d kbit/s\n", samplerate, bitrate);
    }
    shine_close(enc);
}

int main(void)
{
    /* MPEG-1 and MPEG-2 combinations whose slots per frame are a whole number */
    check_config(16000, 24);
    check_config(16000, 48);
    check_config(16000, 96);
    check_config(32000, 48);
    check_config(32000, 96);
    check_config(32000, 192);
    check_config(8000, 24);
    check_config(8000, 48);
    /* Combinations that were already exact or that need padding */
    check_config(16000, 32);
    check_config(32000, 64);
    check_config(44100, 128);
    check_config(48000, 128);
    check_config(22050, 32);

    if (failures) {
        fprintf(stderr, "%d check(s) failed\n", failures);
        return 1;
    }
    printf("all shine slot tests passed\n");
    return 0;
}
