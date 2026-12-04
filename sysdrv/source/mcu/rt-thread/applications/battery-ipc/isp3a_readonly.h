/*
 * OKO ISP3A read-only MCU loop (research/aov-isp3a-keepmedia).
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef __ISP3A_READONLY_H__
#define __ISP3A_READONLY_H__

#include <rtthread.h>

#ifdef RT_USING_RK_ISP3A_READONLY
rt_err_t isp3a_readonly_start(void);
#endif

#endif /* __ISP3A_READONLY_H__ */