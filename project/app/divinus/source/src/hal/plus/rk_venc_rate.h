#pragma once

#include "rk_venc.h"

/* Fills only the rate-control block of a VENC channel attribute from the
 * HAL video configuration.  This is the single codec x mode mapping shared by
 * channel creation and the live RC update, so a live change cannot drift from
 * what a fresh start would program.  Returns EXIT_FAILURE for a mode the
 * codec does not support; the caller keeps the previous rate untouched. */
int rk_venc_rate_set(rk_venc_rate *rate, hal_vidcodec codec,
    const hal_vidconfig *config);