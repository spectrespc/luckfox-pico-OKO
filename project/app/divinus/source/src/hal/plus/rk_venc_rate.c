#include "rk_venc_rate.h"

static void rk_venc_rate_h26x_cbr(rk_venc_rate *rate, rk_venc_ratemode mode,
    const hal_vidconfig *config)
{
    rk_venc_rate_h26xcbr cbr = { .gop = config->gop,
        .statTime = 1, .srcFpsNum = config->framerate, .srcFpsDen = 1,
        .dstFpsNum = config->framerate, .dstFpsDen = 1,
        .bitrate = config->bitrate };

    rate->mode = mode;
    if (mode == RK_VENC_RATEMODE_H264CBR)
        rate->h264Cbr = cbr;
    else
        rate->h265Cbr = cbr;
}

static void rk_venc_rate_h26x_vbr(rk_venc_rate *rate, rk_venc_ratemode mode,
    const hal_vidconfig *config)
{
    rk_venc_rate_h26xvbr vbr = { .gop = config->gop,
        .statTime = 1, .srcFpsNum = config->framerate, .srcFpsDen = 1,
        .dstFpsNum = config->framerate, .dstFpsDen = 1,
        .bitrate = config->bitrate,
        .maxBitrate = MAX(config->bitrate, config->maxBitrate),
        .minBitrate = MIN(config->bitrate, config->maxBitrate) };

    rate->mode = mode;
    switch (mode) {
        case RK_VENC_RATEMODE_H264VBR:  rate->h264Vbr = vbr; break;
        case RK_VENC_RATEMODE_H264AVBR: rate->h264Avbr = vbr; break;
        case RK_VENC_RATEMODE_H265VBR:  rate->h265Vbr = vbr; break;
        case RK_VENC_RATEMODE_H265AVBR: rate->h265Avbr = vbr; break;
        default: break;
    }
}

static void rk_venc_rate_h26x_qp(rk_venc_rate *rate, rk_venc_ratemode mode,
    const hal_vidconfig *config)
{
    rk_venc_rate_h26xqp qp = { .gop = config->gop,
        .srcFpsNum = config->framerate, .srcFpsDen = 1,
        .dstFpsNum = config->framerate, .dstFpsDen = 1,
        .interQual = config->maxQual, .predQual = config->minQual,
        .bipredQual = config->minQual };

    rate->mode = mode;
    if (mode == RK_VENC_RATEMODE_H264QP)
        rate->h264Qp = qp;
    else
        rate->h265Qp = qp;
}

int rk_venc_rate_set(rk_venc_rate *rate, hal_vidcodec codec,
    const hal_vidconfig *config)
{
    if (!rate || !config) return EXIT_FAILURE;

    /* Validate before touching the destination: a rejected live update must
     * leave the channel's current rate block intact. */
    if (codec == HAL_VIDCODEC_JPG || codec == HAL_VIDCODEC_MJPG) {
        if (config->mode != HAL_VIDMODE_CBR &&
            config->mode != HAL_VIDMODE_VBR &&
            config->mode != HAL_VIDMODE_QP)
            return EXIT_FAILURE;
    } else if (codec == HAL_VIDCODEC_H264 || codec == HAL_VIDCODEC_H265) {
        if (config->mode != HAL_VIDMODE_CBR &&
            config->mode != HAL_VIDMODE_VBR &&
            config->mode != HAL_VIDMODE_QP &&
            config->mode != HAL_VIDMODE_AVBR)
            return EXIT_FAILURE;
    } else {
        return EXIT_FAILURE;
    }

    memset(rate, 0, sizeof(*rate));

    if (codec == HAL_VIDCODEC_JPG || codec == HAL_VIDCODEC_MJPG) {
        switch (config->mode) {
            case HAL_VIDMODE_CBR:
                rate->mode = RK_VENC_RATEMODE_MJPGCBR;
                rate->mjpgCbr = (rk_venc_rate_mjpgcbr){ .statTime = 1,
                    .srcFpsNum = config->framerate, .srcFpsDen = 1,
                    .dstFpsNum = config->framerate, .dstFpsDen = 1,
                    .bitrate = config->bitrate };
                return EXIT_SUCCESS;
            case HAL_VIDMODE_VBR:
                rate->mode = RK_VENC_RATEMODE_MJPGVBR;
                rate->mjpgVbr = (rk_venc_rate_mjpgvbr){ .statTime = 1,
                    .srcFpsNum = config->framerate, .srcFpsDen = 1,
                    .dstFpsNum = config->framerate, .dstFpsDen = 1,
                    .bitrate = config->bitrate,
                    .maxBitrate = MAX(config->bitrate, config->maxBitrate),
                    .minBitrate = MIN(config->bitrate, config->maxBitrate) };
                return EXIT_SUCCESS;
            case HAL_VIDMODE_QP:
                rate->mode = RK_VENC_RATEMODE_MJPGQP;
                rate->mjpgQp = (rk_venc_rate_mjpgqp){ .srcFpsNum = config->framerate,
                    .srcFpsDen = 1, .dstFpsNum = config->framerate, .dstFpsDen = 1,
                    .quality = config->maxQual };
                return EXIT_SUCCESS;
            default:
                return EXIT_FAILURE;
        }
    }

    if (codec == HAL_VIDCODEC_H265) {
        switch (config->mode) {
            case HAL_VIDMODE_CBR:
                rk_venc_rate_h26x_cbr(rate, RK_VENC_RATEMODE_H265CBR, config);
                return EXIT_SUCCESS;
            case HAL_VIDMODE_VBR:
                rk_venc_rate_h26x_vbr(rate, RK_VENC_RATEMODE_H265VBR, config);
                return EXIT_SUCCESS;
            case HAL_VIDMODE_AVBR:
                rk_venc_rate_h26x_vbr(rate, RK_VENC_RATEMODE_H265AVBR, config);
                return EXIT_SUCCESS;
            case HAL_VIDMODE_QP:
                rk_venc_rate_h26x_qp(rate, RK_VENC_RATEMODE_H265QP, config);
                return EXIT_SUCCESS;
            default:
                return EXIT_FAILURE;
        }
    }

    if (codec == HAL_VIDCODEC_H264) {
        switch (config->mode) {
            case HAL_VIDMODE_CBR:
                rk_venc_rate_h26x_cbr(rate, RK_VENC_RATEMODE_H264CBR, config);
                return EXIT_SUCCESS;
            case HAL_VIDMODE_VBR:
                rk_venc_rate_h26x_vbr(rate, RK_VENC_RATEMODE_H264VBR, config);
                return EXIT_SUCCESS;
            case HAL_VIDMODE_AVBR:
                rk_venc_rate_h26x_vbr(rate, RK_VENC_RATEMODE_H264AVBR, config);
                return EXIT_SUCCESS;
            case HAL_VIDMODE_QP:
                rk_venc_rate_h26x_qp(rate, RK_VENC_RATEMODE_H264QP, config);
                return EXIT_SUCCESS;
            default:
                return EXIT_FAILURE;
        }
    }

    return EXIT_FAILURE;
}