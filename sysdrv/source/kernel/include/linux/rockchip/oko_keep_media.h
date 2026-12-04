/* SPDX-License-Identifier: (GPL-2.0+ OR MIT) */
/*
 * OKO keep-media-suspend switch.
 *
 * Research path for the AP-only pseudo-suspend: when the AP is parked in WFI
 * with the PMU FSM off, the media pipeline (SC230AI -> DPHY -> CSI2 -> rkcif
 * -> rkisp) must not be torn down by the system-sleep callbacks, so the HPMCU
 * can keep reading the ISP 3A statistics over its read-only register window.
 *
 * The switch is advertised by the DT property "oko,keep-media-suspend" on the
 * rockchip,pm-config node and defaults to off: the product suspend path stays
 * byte-for-byte unchanged unless user space opts in through sysfs.
 */

#ifndef __ROCKCHIP_OKO_KEEP_MEDIA_H
#define __ROCKCHIP_OKO_KEEP_MEDIA_H

#include <linux/compiler.h>
#include <linux/types.h>

/* Defined in drivers/soc/rockchip/oko_keep_media.c and exported for the
 * rkisp/rkcif/sensor modules. */
extern bool oko_keep_media_suspend;

static inline bool oko_keep_media_suspend_on(void)
{
	return READ_ONCE(oko_keep_media_suspend);
}

#endif /* __ROCKCHIP_OKO_KEEP_MEDIA_H */