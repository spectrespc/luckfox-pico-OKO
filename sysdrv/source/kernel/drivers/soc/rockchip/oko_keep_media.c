// SPDX-License-Identifier: GPL-2.0+ OR MIT
/*
 * OKO keep-media-suspend switch storage.
 *
 * Kept in an always-built object under drivers/soc/rockchip so both the
 * built-in rockchip-pm-config driver and the loadable ISP/CIF/sensor modules
 * can share one flag.  See include/linux/rockchip/oko_keep_media.h.
 */

#include <linux/compiler.h>
#include <linux/export.h>
#include <linux/types.h>
#include <linux/rockchip/oko_keep_media.h>

bool oko_keep_media_suspend;
EXPORT_SYMBOL_GPL(oko_keep_media_suspend);