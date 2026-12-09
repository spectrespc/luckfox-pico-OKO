/**
 * OKO ISP3A read-only MCU loop (research/aov-isp3a-keepmedia).
 *
 * SPDX-License-Identifier: Apache-2.0
 *
 * Contract (do not relax without a new plan revision):
 *
 *   - The AP owns the ISP, the sensor and the i2c bus.  The MCU never calls
 *     start_stream()/RK_DEVICE_CTRL_ISP_STREAM_ON, never opens the SC230AI
 *     and never touches i2c4.
 *   - The MCU only reads the ISP register block at 0xffa00000 (via
 *     RKISP_READ); there is no RKISP_WRITE in this file.  The 3A interrupt
 *     status is *not* cleared: the AP driver does that after resume.
 *   - The mailbox (0xff5c0000) is the only write target: the A2B handshake
 *     commands and the B2A status acknowledge.  That is the A2B protocol,
 *     not ISP ownership.
 *
 * Protocol (symmetric with rv1106_pm.c's alwayson branch):
 *
 *   MCU -> AP  CMD_MCU_ALWAYSON_READY  parked, send ENTER
 *   AP -> MCU  CMD_AP_ALWAYSON_ENTER   AP is in WFI, the pipeline is live
 *   MCU -> AP  CMD_AP_RESUME           motion detected, AP takes over
 *   AP -> MCU  CMD_AP_ALWAYSON_EXIT    AP is resuming, stop monitoring
 *
 * Gated by RT_USING_RK_ISP3A_READONLY (board oko-isp3a-sc230ai-ADC) and
 * depends on RT_USING_RK_ALWAYSON.  Every other MCU board is byte-identical.
 */

#include <hal_base.h>
#include <rtdevice.h>
#include <rthw.h>
#include <rtthread.h>

#include "rk_meta_wakeup_param.h"
#include "rk_meta.h"
#include "sensor_2a_common.h"

#ifdef RT_USING_RK_ISP3A_READONLY

#include "../drivers/isp3/drv_isp3.h"
#include "../drivers/isp3/regs_v3x.h"

#include "isp3a_readonly.h"

#define CMD_AP_RESUME           0x12345601
#define CMD_AP_ALWAYSON_ENTER   0x12345610
#define CMD_AP_ALWAYSON_EXIT    0x12345611
#define CMD_MCU_ALWAYSON_READY  0x1234560e
#define CMD_MCU_HEARTBEAT       0x1234560f
/* The AP waits for this ack after ENTER; without it a stale handshake can
 * leave the AP in WFI with no MCU polling and no heartbeat (KI-088). */
#define CMD_MCU_ALWAYSON_ENTER_ACK 0x12345612

/* One poll per half frame at the product 25 fps. */
#define ISP3A_POLL_MS           20
/* Frames used to settle the stats after ENTER before MD is armed. */
#define ISP3A_SETTLE_FRAMES     8
/* Slow baseline: EMA weight 1/16 of the current value. */
#define ISP3A_EMA_SHIFT         4
/* Wake when the absolute BAY3D difference exceeds this share of the base. */
#define ISP3A_MD_TRIGGER_PCT    30
/* Small absolute floor so a near-zero base cannot trigger on rounding. */
#define ISP3A_MD_MIN_DELTA      1000
/* Consecutive over-threshold samples required to wake the AP. */
#define ISP3A_MD_DEBOUNCE       3
/*
 * Bench-only timed wake (ae_wakeup_mode=5): stay read-only for this long,
 * then send AP_RESUME.  It gives R1/R2 a real 10 s sleep window without the
 * broken RTC wake and without depending on scene motion.  Production modes
 * 0/1/2 are unchanged.
 */
#define ISP3A_DELAY_MODE        5
#define ISP3A_DELAY_MS          10000

struct isp3a_stats {
    uint32_t ris;
    uint32_t ae_mean;
    uint32_t awb_sum;
    uint32_t lodif_0;
    uint32_t lodif_1;
    uint32_t hidif_0;
    uint32_t hidif_1;
    uint32_t lodif;
    uint32_t hidif;
    uint32_t bay3d_en;
    uint32_t ae_ready;
    /*
     * RTC/GIC wake diagnostics (read-only): RTC_STATUS0[7:0],
     * RTC_INT0_EN[7:0], GICD pending/enable for SPI 98.  The MCU only reads
     * them; they are not ISP writes.
     */
    uint32_t dbg;
};

static struct MBOX_REG *isp3a_mbox = MBOX;
static const int isp3a_mbox_chn = MBOX_CH_0;

static void isp3a_send_cmd(uint32_t cmd)
{
    struct MBOX_CMD_DAT msg;

    msg.CMD = cmd;
    msg.DATA = 0;
    HAL_MBOX_SendMsg2(isp3a_mbox, isp3a_mbox_chn, &msg, false);
}

static int isp3a_take_cmd(uint32_t *cmd)
{
    if (!(isp3a_mbox->A2B_STATUS & BIT(isp3a_mbox_chn)))
        return 0;

    *cmd = isp3a_mbox->A2B[isp3a_mbox_chn].CMD;
    /* MBOX_CHAN_INT_STATUS is write-one-to-clear. */
    isp3a_mbox->A2B_STATUS = BIT(isp3a_mbox_chn);
    return 1;
}

/*
 * Read-only snapshot of the ISP 3A statistics.  Keep every access a read:
 * the whole point of this mode is that the MCU never alters the ISP state.
 */
static void isp3a_read_stats(struct isp3a_stats *s)
{
    s->ris = RKISP_READ(ISP3X_ISP_3A_RIS);
    s->ae_ready = RKISP_READ(ISP3X_RAWAE_LITE_CTRL) & BIT(31) ? 1 : 0;
    s->ae_mean = RKISP_READ(ISP3X_RAWAE_LITE_RO_MEAN);
    s->awb_sum = RKISP_READ(ISP3X_RAWAWB_SUM_RGAIN_NOR_0);
    s->bay3d_en = RKISP_READ(ISP3X_BAY3D_CTRL) & BIT(0) ? 1 : 0;
    s->lodif_0 = RKISP_READ(ISP3X_BAY3D_LODIF_STAT0);
    s->lodif_1 = RKISP_READ(ISP3X_BAY3D_LODIF_STAT1);
    s->hidif_0 = RKISP_READ(ISP3X_BAY3D_HIDIF_STAT0);
    s->hidif_1 = RKISP_READ(ISP3X_BAY3D_HIDIF_STAT1);
    s->lodif = s->lodif_0 + s->lodif_1;
    s->hidif = s->hidif_0 + s->hidif_1;

    /*
     * RTC alarm / GIC SPI 98 wake diagnostics.  RTC_STATUS0 bit 4 is
     * ALARM_INT_STATUS, RTC_INT0_EN should be 0xff when the alarm is armed.
     * GICD_ISPENDR/ISENABLER for hwirq 98 (SPI 98 -> word 3, bit 2).
     */
    s->dbg = ((*(volatile uint32_t *)0xff1c0040) & 0xff) |
             (((*(volatile uint32_t *)0xff1c0048) & 0xff) << 8) |
             ((((*(volatile uint32_t *)0xff1f120c) >> 2) & 0x1) << 16) |
             ((((*(volatile uint32_t *)0xff1f110c) >> 2) & 0x1) << 17);
}

/*
 * Publish the last read-only 2A view into the MCU meta so the AP can dump it
 * after resume (same rtt_2a_res block the vendor fast-AE loop fills).  This is
 * a parse of registers, not a write to the ISP; ae_stats[0] carries the RAWAE
 * lite mean as a research-only debug slot (no AP consumer reads it).
 */
static void isp3a_publish_2a(const struct isp3a_stats *s)
{
    struct meta_head *metahead_p = (struct meta_head *)RT_USING_META_DDR_ADRESS;
    struct ae_awb_init_cfg *ae_awb;

    if (!metahead_p->load)
        return;

    ae_awb = (struct ae_awb_init_cfg *)(metahead_p->load + AE_TABLE_OFFSET);
    ae_awb->rtt_res.ae_stats[0] = s->ae_mean;
    ae_awb->rtt_res.last_lodif_0 = s->lodif_0;
    ae_awb->rtt_res.last_lodif_1 = s->lodif_1;
    ae_awb->rtt_res.last_hidif_0 = s->hidif_0;
    ae_awb->rtt_res.last_hidif_1 = s->hidif_1;
}

static uint32_t isp3a_absdiff(uint32_t a, uint32_t b)
{
    return a > b ? a - b : b - a;
}

/*
 * BAY3D motion verdict, computed only from register reads.  The baseline is
 * a slow EMA so a static scene converges while an abrupt change (a hand in
 * front of the lens) leaves a large difference for several frames.
 */
struct isp3a_md_state {
    int frames;
    uint32_t base_lodif;
    uint32_t base_hidif;
    uint32_t streak;
};

/*
 * Variant C: a structured log ring in reserved DDR (see the AOV DTS
 * isp3a-log@1660000).  The MCU writes one entry per poll while the AP is in
 * WFI; the AP reads it with /dev/mem after resume.  This is independent of
 * UART2, which the AP Linux driver owns, and does not wake the AP.
 */
#define ISP3A_LOG_ADDR          0x01660000
#define ISP3A_LOG_MAGIC         0x4933414c /* "I3AL" */
#define ISP3A_LOG_ENTRIES       1024

#define ISP3A_LOG_READY         1
#define ISP3A_LOG_ENTER         2
#define ISP3A_LOG_POLL          3
#define ISP3A_LOG_RESUME        4
#define ISP3A_LOG_EXIT          5
#define ISP3A_LOG_TIMEOUT       6
#define ISP3A_LOG_HEARTBEAT     7
#define ISP3A_LOG_POLL_PRE      8
#define ISP3A_LOG_POLL_POST     9

struct isp3a_log_entry {
    uint32_t seq;
    uint32_t tick;
    uint32_t state;
    uint32_t ris;
    uint32_t ae_mean;
    uint32_t awb_sum;
    uint32_t lodif;
    uint32_t hidif;
    uint32_t base_lodif;
    uint32_t base_hidif;
    uint32_t motion;
    uint32_t streak;
    uint32_t dbg;
};

struct isp3a_log_ring {
    uint32_t magic;
    uint32_t head;
    uint32_t tail;
    uint32_t entries;
    uint32_t dropped;
    uint32_t pad[3];
    struct isp3a_log_entry e[ISP3A_LOG_ENTRIES];
};

static volatile struct isp3a_log_ring *const isp3a_ring =
    (volatile struct isp3a_log_ring *)ISP3A_LOG_ADDR;

static void isp3a_log_init(void)
{
    if (isp3a_ring->magic == ISP3A_LOG_MAGIC)
        return;

    isp3a_ring->entries = ISP3A_LOG_ENTRIES;
    isp3a_ring->head = 0;
    isp3a_ring->tail = 0;
    isp3a_ring->dropped = 0;
    isp3a_ring->magic = ISP3A_LOG_MAGIC;
    rt_hw_cpu_dcache_ops(RT_HW_CACHE_FLUSH, (void *)&isp3a_ring->magic,
                         sizeof(isp3a_ring->magic) + sizeof(isp3a_ring->head) +
                         sizeof(isp3a_ring->tail) + sizeof(isp3a_ring->entries) +
                         sizeof(isp3a_ring->dropped));
}

static void isp3a_log_write(uint32_t state, const struct isp3a_stats *s,
                            const struct isp3a_md_state *md, int motion)
{
    struct isp3a_log_entry *e;
    uint32_t idx;

    if (isp3a_ring->magic != ISP3A_LOG_MAGIC)
        isp3a_log_init();

    idx = isp3a_ring->head % isp3a_ring->entries;
    e = (struct isp3a_log_entry *)&isp3a_ring->e[idx];
    e->seq = isp3a_ring->head;
    e->tick = rt_tick_get();
    e->state = state;
    e->ris = s ? s->ris : 0;
    e->ae_mean = s ? s->ae_mean : 0;
    e->awb_sum = s ? s->awb_sum : 0;
    e->lodif = s ? s->lodif : 0;
    e->hidif = s ? s->hidif : 0;
    e->base_lodif = md ? md->base_lodif : 0;
    e->base_hidif = md ? md->base_hidif : 0;
    e->motion = (uint32_t)motion;
    e->streak = md ? md->streak : 0;
    e->dbg = s ? s->dbg : 0;

    rt_hw_cpu_dcache_ops(RT_HW_CACHE_FLUSH, (void *)e, sizeof(*e));

    isp3a_ring->head++;
    if (isp3a_ring->head - isp3a_ring->tail > isp3a_ring->entries) {
        isp3a_ring->tail = isp3a_ring->head - isp3a_ring->entries;
        isp3a_ring->dropped++;
    }
    rt_hw_cpu_dcache_ops(RT_HW_CACHE_FLUSH, (void *)&isp3a_ring->head,
                         sizeof(isp3a_ring->head) + sizeof(isp3a_ring->tail) +
                         sizeof(isp3a_ring->dropped));
}

static int isp3a_md_update(struct isp3a_md_state *md,
                           const struct isp3a_stats *s)
{
    uint32_t delta, level;

    if (!s->bay3d_en)
        return 0;

    if (md->frames < ISP3A_SETTLE_FRAMES) {
        /* While settling the EMA is seeded from the current sample. */
        if (md->frames == 0) {
            md->base_lodif = s->lodif;
            md->base_hidif = s->hidif;
        } else {
            md->base_lodif +=
                ((int32_t)s->lodif - (int32_t)md->base_lodif) >>
                ISP3A_EMA_SHIFT;
            md->base_hidif +=
                ((int32_t)s->hidif - (int32_t)md->base_hidif) >>
                ISP3A_EMA_SHIFT;
        }
        md->frames++;
        return 0;
    }

    delta = isp3a_absdiff(s->lodif, md->base_lodif) +
            isp3a_absdiff(s->hidif, md->base_hidif);
    level = md->base_lodif + md->base_hidif;

    if (delta > ISP3A_MD_MIN_DELTA &&
        (uint64_t)delta * 100 >= (uint64_t)level * ISP3A_MD_TRIGGER_PCT) {
        md->streak++;
    } else {
        md->streak = 0;
        md->base_lodif +=
            ((int32_t)s->lodif - (int32_t)md->base_lodif) >> ISP3A_EMA_SHIFT;
        md->base_hidif +=
            ((int32_t)s->hidif - (int32_t)md->base_hidif) >> ISP3A_EMA_SHIFT;
    }

    return md->streak >= ISP3A_MD_DEBOUNCE;
}

static void isp3a_log(const struct isp3a_stats *s, const struct isp3a_md_state *md,
                      int motion)
{
    rt_kprintf("isp3a: t=%u ris=%08x ae=%u/%08x awb=%08x "
               "lo=%u hi=%u base=%u/%u md=%d\n",
               rt_tick_get(), s->ris, s->ae_mean, s->ae_ready,
               s->awb_sum, s->lodif, s->hidif,
               md->base_lodif, md->base_hidif, motion);
}

/*
 * Wait for EXIT after a RESUME (or after an RTC wake).  The AP always sends
 * EXIT when it leaves WFI, so this is the only place the loop leaves the
 * monitoring state.
 */
/*
 * Return 0 after EXIT (park and send READY), or 1 when the next ENTER
 * already arrived.  The AP may re-arm before this thread has seen the EXIT;
 * consuming that ENTER here and entering directly avoids a lost handshake
 * (seen on the second manual cycle on 2026-12-05).
 */
static int isp3a_wait_exit(void)
{
    uint32_t cmd;
    int waited = 0;

    while (waited < 10000) {
        if (isp3a_take_cmd(&cmd)) {
            if (cmd == CMD_AP_ALWAYSON_EXIT)
                return 0;
            if (cmd == CMD_AP_ALWAYSON_ENTER)
                return 1;
        }
        rt_thread_sleep(10);
        waited += 10;
    }

    isp3a_log_write(ISP3A_LOG_TIMEOUT, NULL, NULL, 0);
    rt_kprintf("isp3a: exit timeout\n");
    return 0;
}

static rt_err_t isp3a_readonly_loop(void)
{
    struct wakeup_param_info *wakeup_param =
        (struct wakeup_param_info *)(RT_USING_META_DDR_ADRESS +
                                     WAKEUP_PARAM_OFFSET);
    struct MBOX_CLIENT mbox_cl = { .name = "mcu-isp3a" };
    struct isp3a_stats stats;
    struct isp3a_md_state md;
    uint32_t cmd;
    uint32_t force_start = 0;
    uint32_t last_motion = 0;
    int motion;
    int next_enter = 0;
    int log_div = 0;

    HAL_MBOX_Init(isp3a_mbox, false);
    if (HAL_MBOX_RegisterClient(isp3a_mbox, isp3a_mbox_chn, &mbox_cl) != HAL_OK) {
        rt_kprintf("isp3a: mailbox register failed\n");
        return RT_ERROR;
    }
    isp3a_mbox->B2A_INTEN |= BIT(isp3a_mbox_chn);
    isp3a_send_cmd(CMD_MCU_ALWAYSON_READY);
    isp3a_log_init();
    isp3a_log_write(ISP3A_LOG_READY, NULL, NULL, 0);
    rt_kprintf("isp3a: ready\n");

    for (;;) {
        while (!next_enter && !isp3a_take_cmd(&cmd))
            rt_thread_sleep(10);
        if (next_enter) {
            next_enter = 0;
            cmd = CMD_AP_ALWAYSON_ENTER;
        }

        if (cmd != CMD_AP_ALWAYSON_ENTER) {
            rt_kprintf("isp3a: wait cmd %08x\n", cmd);
            continue;
        }

        rt_kprintf("isp3a: enter\n");
        isp3a_log_write(ISP3A_LOG_ENTER, NULL, NULL, 0);
        /* The kernel waits for this ENTER entry in the DDR ring (state 2);
         * a mailbox ACK would raise the MCU-mailbox IRQ and wake the AP
         * immediately, killing the poll window (KI-088). */
        force_start = rt_tick_get();
        last_motion = force_start;
        /* divinus writes quiet_timeout_s through /dev/mem before "mem";
         * invalidate only that field so the MCU sees the new value. */
        rt_hw_cpu_dcache_ops(RT_HW_CACHE_INVALIDATE,
                             (void *)&wakeup_param->quiet_timeout_s,
                             sizeof(wakeup_param->quiet_timeout_s));
        memset(&md, 0, sizeof(md));

        /*
         * Count this capture window exactly like the vendor fast-AE loop so
         * the existing mcu_run_count/mcu_max_run_count policy keeps working.
         */
        wakeup_param->mcu_run_count++;

        /* First 3A snapshot before the poll sleep: the AP can wake from the
         * alwayson WFI within tens of ms, so a 44 ms pre-poll sleep leaves
         * the ring without any POLL (KI-084). */
        isp3a_log_write(ISP3A_LOG_POLL_PRE, NULL, NULL, 0);
        isp3a_read_stats(&stats);
        isp3a_log_write(ISP3A_LOG_POLL_POST, &stats, &md, 0);
        isp3a_publish_2a(&stats);
        motion = isp3a_md_update(&md, &stats);
        if (motion)
            last_motion = rt_tick_get();
        isp3a_log_write(ISP3A_LOG_POLL, &stats, &md, motion);

        /*
         * Drain any stale A2B command before entering the loop: a leftover
         * EXIT from the previous cycle would otherwise be consumed on the
         * first iteration and close the loop before any 3A snapshot.
         */
        while (isp3a_take_cmd(&cmd)) {
            if (cmd == CMD_AP_ALWAYSON_EXIT)
                rt_kprintf("isp3a: stale exit drained\n");
        }

        for (;;) {
            isp3a_read_stats(&stats);
            isp3a_publish_2a(&stats);
            motion = isp3a_md_update(&md, &stats);
            if (motion)
                last_motion = rt_tick_get();
            isp3a_log_write(ISP3A_LOG_POLL, &stats, &md, motion);

            if (isp3a_take_cmd(&cmd)) {
                if (cmd == CMD_AP_ALWAYSON_EXIT) {
                    isp3a_log_write(ISP3A_LOG_EXIT, &stats, &md, 0);
                    rt_kprintf("isp3a: exit\n");
                    break;
                }
                if (cmd == CMD_AP_ALWAYSON_ENTER) {
                    rt_thread_sleep(ISP3A_POLL_MS);
                    continue;
                }
                rt_kprintf("isp3a: loop cmd %08x\n", cmd);
            }

            if (++log_div >= 2) {
                log_div = 0;
                isp3a_log(&stats, &md, motion);
            }

            /*
             * ae_wakeup_mode: 0 = use the BAY3D verdict, 1 = force a wake,
             * 2 = force quiet.  mcu_max_run_count is the same absolute
             * safety valve as in the vendor loop.
             */
            if (wakeup_param->ae_wakeup_mode == 2)
                motion = 0;
            else if (wakeup_param->ae_wakeup_mode == 1)
                motion = 1;
            if (wakeup_param->ae_wakeup_mode == ISP3A_DELAY_MODE) {
                if ((int32_t)(rt_tick_get() - force_start) >=
                    (int32_t)rt_tick_from_millisecond(ISP3A_DELAY_MS))
                    motion = 1;
                else
                    motion = 0;
            }
            if (wakeup_param->mcu_max_run_count != -1 &&
                wakeup_param->mcu_run_count > wakeup_param->mcu_max_run_count)
                motion = 1;

            /*
             * Quiet-wake fallback: no motion for quiet_timeout_s seconds.
             * Send a distinct heartbeat command so the AP reports
             * alwayson_heartbeat; motion still reports alwayson_motion.
             */
            if (!motion && wakeup_param->quiet_timeout_s &&
                (int32_t)(rt_tick_get() - last_motion) >=
                (int32_t)rt_tick_from_millisecond(
                    wakeup_param->quiet_timeout_s * 1000)) {
                isp3a_log_write(ISP3A_LOG_HEARTBEAT, &stats, &md, 0);
                rt_kprintf("isp3a: quiet %us, heartbeat\n",
                           wakeup_param->quiet_timeout_s);
                isp3a_send_cmd(CMD_MCU_HEARTBEAT);
                next_enter = isp3a_wait_exit();
                break;
            }

            if (motion) {
                isp3a_log_write(ISP3A_LOG_RESUME, &stats, &md, 1);
                rt_kprintf("isp3a: motion, resume\n");
                isp3a_send_cmd(CMD_AP_RESUME);
                next_enter = isp3a_wait_exit();
                break;
            }

            rt_thread_sleep(ISP3A_POLL_MS);
        }

        /* The AP owns the ISP again; park until the next ENTER unless the
         * ENTER was already consumed by isp3a_wait_exit(). */
        if (!next_enter)
            isp3a_send_cmd(CMD_MCU_ALWAYSON_READY);
    }

    return RT_EOK;
}

static void isp3a_readonly_thread(void *arg)
{
    (void)arg;
    isp3a_readonly_loop();
}

static bool isp3a_started;

rt_err_t isp3a_readonly_start(void)
{
    rt_thread_t tid;

    if (isp3a_started)
        return RT_EBUSY;

    tid = rt_thread_create("isp3a", isp3a_readonly_thread, RT_NULL,
                           8192, RT_THREAD_PRIORITY_MAX / 2, 10);
    if (!tid) {
        rt_kprintf("isp3a: cannot create the loop thread\n");
        return RT_ERROR;
    }

    isp3a_started = true;
    rt_thread_startup(tid);
    return RT_EOK;
}

#endif /* RT_USING_RK_ISP3A_READONLY */