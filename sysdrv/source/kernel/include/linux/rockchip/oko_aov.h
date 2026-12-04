/* SPDX-License-Identifier: (GPL-2.0+ OR MIT) */
/*
 * OKO AOV wake proxy state shared between the rockchip-pm sysfs driver
 * (drivers/soc/rockchip/rockchip_pm_config.c) and the RV1106 suspend path
 * (arch/arm/mach-rockchip/rv1106_pm.c).
 *
 * The driver owns the attributes and the user policy; the PM code only reads
 * the enabled flag and publishes the last MCU decision.  Both files are
 * built-in for the AOV profile (CONFIG_RV1106_HPMCU_FAST_WAKEUP=y), which is
 * also the only configuration where this interface exists.
 */

#ifndef __ROCKCHIP_OKO_AOV_H
#define __ROCKCHIP_OKO_AOV_H

#include <linux/compiler.h>
#include <linux/types.h>

enum oko_aov_state {
	OKO_AOV_OFF = 0,
	OKO_AOV_UNSUPPORTED,
	OKO_AOV_ARMED,
	OKO_AOV_QUIET,
	OKO_AOV_MOTION,
	OKO_AOV_TIMEOUT,
	OKO_AOV_HEARTBEAT,
	OKO_AOV_ALWAYSON_MOTION,
	OKO_AOV_ALWAYSON_HEARTBEAT,
};

/*
 * OKO two-tier AOV wake: consecutive mailbox timeouts after which the AP
 * resumes Linux even when the heartbeat period is not reached, so divinus can
 * disarm an unresponsive MCU instead of sleeping on a dead proxy forever.
 */
#define OKO_AOV_TIMEOUT_LIMIT 3

#ifdef CONFIG_RV1106_HPMCU_FAST_WAKEUP
extern bool oko_aov_enabled;
extern u32 oko_aov_state;
/* Quiet cycles (including mailbox timeouts) between two full Linux resumes.
 * 0 keeps the old "never resume from a quiet cycle" behaviour. */
extern u32 oko_aov_heartbeat_wakes;
extern u32 oko_aov_quiet_wakes;
extern u32 oko_aov_timeout_streak;
/*
 * AP-only suspend (pseudo-sleep): the AP stays in WFI, the PMU FSM is not
 * started, and the MCU keeps the ISP.  The mode is armed separately from the
 * mem wake proxy so the two paths cannot be mixed by accident.
 */
extern bool oko_aov_alwayson;
extern u32 oko_aov_mcu_heartbeat_s;
/*
 * R1 bring-up without the MCU: skip the A2B handshake and wake only on the
 * RTC watchdog, so the keep-media kernel gate can be tested alone.  The DT
 * property oko,aov-alwayson-nomcu advertises it; sysfs toggles the flag.
 */
extern bool oko_aov_alwayson_nomcu;

static inline void oko_aov_set_state(enum oko_aov_state state)
{
	WRITE_ONCE(oko_aov_state, state);
}
#else
/* Keep the PM code compilable when the feature is off; the stores fold away
 * and the interface is never exposed to user space.  Do not use a macro named
 * oko_aov_state: it would rename the enum tag in the inline helper below.
 * The stubs must be writable: the suspend path uses WRITE_ONCE on the
 * counters even though IS_ENABLED() makes that code unreachable. */
static bool oko_aov_enabled __maybe_unused;
static u32 oko_aov_state __maybe_unused;
static u32 oko_aov_heartbeat_wakes __maybe_unused;
static u32 oko_aov_quiet_wakes __maybe_unused;
static u32 oko_aov_timeout_streak __maybe_unused;
static bool oko_aov_alwayson __maybe_unused;
static bool oko_aov_alwayson_nomcu __maybe_unused;
static u32 oko_aov_mcu_heartbeat_s __maybe_unused;

static inline void oko_aov_set_state(enum oko_aov_state state)
{
}
#endif

#endif /* __ROCKCHIP_OKO_AOV_H */