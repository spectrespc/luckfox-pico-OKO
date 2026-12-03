#include <stdio.h>
#include <string.h>

#include "../source/src/hal/plus/rk_venc_rate.h"

static int failures;
static int checks;

static void check(int condition, const char *name)
{
    checks++;
    if (!condition) {
        fprintf(stderr, "FAIL %s\n", name);
        failures++;
    }
}

static void check_eq(unsigned int got, unsigned int want, const char *name)
{
    checks++;
    if (got != want) {
        fprintf(stderr, "FAIL %s: got %u, want %u\n", name, got, want);
        failures++;
    }
}

static hal_vidconfig base_config(hal_vidcodec codec, hal_vidmode mode)
{
    hal_vidconfig config;

    memset(&config, 0, sizeof(config));
    config.codec = codec;
    config.mode = mode;
    config.gop = 60;
    config.framerate = 30;
    config.bitrate = 2000;
    config.maxBitrate = 2500;
    config.minQual = 20;
    config.maxQual = 40;
    return config;
}

static void test_h264_cbr(void)
{
    hal_vidconfig config = base_config(HAL_VIDCODEC_H264, HAL_VIDMODE_CBR);
    rk_venc_rate rate;

    check_eq(rk_venc_rate_set(&rate, config.codec, &config), EXIT_SUCCESS,
        "h264 cbr accepted");
    check_eq(rate.mode, RK_VENC_RATEMODE_H264CBR, "h264 cbr mode");
    check_eq(rate.h264Cbr.gop, 60, "h264 cbr gop");
    check_eq(rate.h264Cbr.srcFpsNum, 30, "h264 cbr src fps");
    check_eq(rate.h264Cbr.dstFpsNum, 30, "h264 cbr dst fps");
    check_eq(rate.h264Cbr.bitrate, 2000, "h264 cbr bitrate");
    check_eq(rate.h264Cbr.statTime, 1, "h264 cbr stat time");
}

static void test_h265_vbr(void)
{
    hal_vidconfig config = base_config(HAL_VIDCODEC_H265, HAL_VIDMODE_VBR);
    rk_venc_rate rate;

    check_eq(rk_venc_rate_set(&rate, config.codec, &config), EXIT_SUCCESS,
        "h265 vbr accepted");
    check_eq(rate.mode, RK_VENC_RATEMODE_H265VBR, "h265 vbr mode");
    check_eq(rate.h265Vbr.gop, 60, "h265 vbr gop");
    check_eq(rate.h265Vbr.bitrate, 2000, "h265 vbr base");
    check_eq(rate.h265Vbr.maxBitrate, 2500, "h265 vbr max");
    check_eq(rate.h265Vbr.minBitrate, 2000, "h265 vbr min");
}

static void test_vbr_orders_min_max(void)
{
    hal_vidconfig config = base_config(HAL_VIDCODEC_H264, HAL_VIDMODE_VBR);
    rk_venc_rate rate;

    config.bitrate = 3000;
    config.maxBitrate = 1000;
    check_eq(rk_venc_rate_set(&rate, config.codec, &config), EXIT_SUCCESS,
        "vbr inverted accepted");
    check_eq(rate.h264Vbr.maxBitrate, 3000, "vbr max wins");
    check_eq(rate.h264Vbr.minBitrate, 1000, "vbr min wins");
}

static void test_qp_modes(void)
{
    hal_vidconfig config = base_config(HAL_VIDCODEC_H265, HAL_VIDMODE_QP);
    rk_venc_rate rate;

    check_eq(rk_venc_rate_set(&rate, config.codec, &config), EXIT_SUCCESS,
        "h265 qp accepted");
    check_eq(rate.mode, RK_VENC_RATEMODE_H265QP, "h265 qp mode");
    check_eq(rate.h265Qp.gop, 60, "h265 qp gop");
    check_eq(rate.h265Qp.interQual, 40, "h265 qp inter");
    check_eq(rate.h265Qp.predQual, 20, "h265 qp pred");
    check_eq(rate.h265Qp.bipredQual, 20, "h265 qp bipred");
}

static void test_avbr(void)
{
    hal_vidconfig config = base_config(HAL_VIDCODEC_H264, HAL_VIDMODE_AVBR);
    rk_venc_rate rate;

    check_eq(rk_venc_rate_set(&rate, config.codec, &config), EXIT_SUCCESS,
        "h264 avbr accepted");
    check_eq(rate.mode, RK_VENC_RATEMODE_H264AVBR, "h264 avbr mode");
    check_eq(rate.h264Avbr.bitrate, 2000, "h264 avbr base");
}

static void test_mjpeg(void)
{
    hal_vidconfig config = base_config(HAL_VIDCODEC_MJPG, HAL_VIDMODE_CBR);
    rk_venc_rate rate;

    check_eq(rk_venc_rate_set(&rate, config.codec, &config), EXIT_SUCCESS,
        "mjpeg cbr accepted");
    check_eq(rate.mode, RK_VENC_RATEMODE_MJPGCBR, "mjpeg cbr mode");
    check_eq(rate.mjpgCbr.bitrate, 2000, "mjpeg cbr bitrate");

    config.mode = HAL_VIDMODE_QP;
    check_eq(rk_venc_rate_set(&rate, config.codec, &config), EXIT_SUCCESS,
        "mjpeg qp accepted");
    check_eq(rate.mode, RK_VENC_RATEMODE_MJPGQP, "mjpeg qp mode");
    check_eq(rate.mjpgQp.quality, 40, "mjpeg qp quality");

    config.mode = HAL_VIDMODE_AVBR;
    check_eq(rk_venc_rate_set(&rate, config.codec, &config), EXIT_FAILURE,
        "mjpeg avbr rejected");
}

static void test_rejects(void)
{
    hal_vidconfig config = base_config(HAL_VIDCODEC_H264, HAL_VIDMODE_CBR);
    rk_venc_rate rate;
    rk_venc_rate sentinel;

    memset(&rate, 0xa5, sizeof(rate));
    sentinel = rate;

    config.mode = HAL_VIDMODE_ABR;
    check_eq(rk_venc_rate_set(&rate, config.codec, &config), EXIT_FAILURE,
        "abr rejected");
    check(!memcmp(&rate, &sentinel, sizeof(rate)),
        "rejected mode leaves the rate untouched");

    check(rk_venc_rate_set(NULL, config.codec, &config) == EXIT_FAILURE,
        "null rate rejected");
    check(rk_venc_rate_set(&rate, config.codec, NULL) == EXIT_FAILURE,
        "null config rejected");
}

int main(void)
{
    test_h264_cbr();
    test_h265_vbr();
    test_vbr_orders_min_max();
    test_qp_modes();
    test_avbr();
    test_mjpeg();
    test_rejects();

    if (failures) {
        fprintf(stderr, "%d/%d checks failed\n", failures, checks);
        return 1;
    }
    printf("ok venc_rate (%d checks)\n", checks);
    return 0;
}