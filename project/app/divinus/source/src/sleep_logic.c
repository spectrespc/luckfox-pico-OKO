/* sleep_logic.c — pure decisions of the two-tier AOV sleep policy. */

#include "sleep_logic.h"

#include <string.h>

const char *sleep_fast_resume_name(sleep_fast_resume_mode mode)
{
    switch (mode)
    {
    case SLEEP_FAST_RESUME_LIVE:
        return "live";
    case SLEEP_FAST_RESUME_STOPSTART:
        return "stopstart";
    case SLEEP_FAST_RESUME_AIQ:
        return "aiq";
    case SLEEP_FAST_RESUME_MEDIA:
        return "media";
    default:
        return "exec";
    }
}

int sleep_fast_resume_from_name(const char *name, sleep_fast_resume_mode *mode)
{
    sleep_fast_resume_mode value;

    if (!name || !mode)
    {
        return -1;
    }
    if (strcmp(name, "exec") == 0)
    {
        value = SLEEP_FAST_RESUME_EXEC;
    }
    else if (strcmp(name, "live") == 0)
    {
        value = SLEEP_FAST_RESUME_LIVE;
    }
    else if (strcmp(name, "stopstart") == 0)
    {
        value = SLEEP_FAST_RESUME_STOPSTART;
    }
    else if (strcmp(name, "aiq") == 0)
    {
        value = SLEEP_FAST_RESUME_AIQ;
    }
    else if (strcmp(name, "media") == 0)
    {
        value = SLEEP_FAST_RESUME_MEDIA;
    }
    else
    {
        return -1;
    }
    *mode = value;
    return 0;
}

int sleep_fast_resume_teardown(sleep_fast_resume_mode mode)
{
    /* The live and aiq strategies keep the vendor pipeline up across mem;
     * media stops/restarts it but keeps the API/network up. */
    return mode == SLEEP_FAST_RESUME_EXEC ||
           mode == SLEEP_FAST_RESUME_STOPSTART ||
           mode == SLEEP_FAST_RESUME_MEDIA;
}

int sleep_fast_resume_park_aiq(sleep_fast_resume_mode mode)
{
    return mode == SLEEP_FAST_RESUME_AIQ;
}

int sleep_fast_resume_restart_services(sleep_fast_resume_mode mode)
{
    /* stopstart re-runs the full service init; media re-runs only the
     * media-dependent services in the same process. */
    return mode == SLEEP_FAST_RESUME_STOPSTART ||
           mode == SLEEP_FAST_RESUME_MEDIA;
}

int sleep_fast_resume_allowed(sleep_fast_resume_mode mode,
                              int pause_available, int resume_available)
{
    if (mode == SLEEP_FAST_RESUME_AIQ)
    {
        return pause_available && resume_available;
    }
    return 1;
}

const char *sleep_aov_mode_name(sleep_aov_mode mode)
{
    switch (mode)
    {
    case SLEEP_AOV_PROXY:
        return "proxy";
    case SLEEP_AOV_ALWAYSON:
        return "alwayson";
    case SLEEP_AOV_BIPC:
        return "bipc";
    default:
        return "off";
    }
}

int sleep_aov_mode_from_name(const char *name, sleep_aov_mode *mode)
{
    sleep_aov_mode value;

    if (!name || !mode)
    {
        return -1;
    }
    if (strcmp(name, "off") == 0)
    {
        value = SLEEP_AOV_OFF;
    }
    else if (strcmp(name, "proxy") == 0)
    {
        value = SLEEP_AOV_PROXY;
    }
    else if (strcmp(name, "alwayson") == 0)
    {
        value = SLEEP_AOV_ALWAYSON;
    }
    else if (strcmp(name, "bipc") == 0)
    {
        value = SLEEP_AOV_BIPC;
    }
    else
    {
        return -1;
    }
    *mode = value;
    return 0;
}

int sleep_aov_mode_needs_kernel_mode(sleep_aov_mode mode)
{
    /* proxy/off must keep the pre-alwayson sysfs set untouched. */
    return mode == SLEEP_AOV_ALWAYSON || mode == SLEEP_AOV_BIPC;
}

int sleep_aov_mode_is_alwayson(sleep_aov_mode mode)
{
    return mode == SLEEP_AOV_ALWAYSON;
}

int sleep_aov_mode_uses_proxy(sleep_aov_mode mode)
{
    return mode == SLEEP_AOV_PROXY;
}

int sleep_aov_mode_is_bipc(sleep_aov_mode mode)
{
    return mode == SLEEP_AOV_BIPC;
}

unsigned int sleep_heartbeat_wakes(unsigned int heartbeat_s,
                                   unsigned int wake_s)
{
    unsigned int wakes;

    if (wake_s == 0)
    {
        return 0;
    }
    /* heartbeat=true with interval 0 keeps the old "due every cycle" meaning
     * (see heartbeat_interval_due); in the two-tier scheme that is N=1. */
    if (heartbeat_s == 0)
    {
        return 1;
    }
    wakes = heartbeat_s / wake_s;
    return wakes ? wakes : 1;
}

int sleep_aov_state_is_heartbeat(const char *state)
{
    return state && (strcmp(state, "heartbeat") == 0 ||
                     strcmp(state, "alwayson_heartbeat") == 0);
}

int sleep_aov_state_is_timeout(const char *state)
{
    return state && strcmp(state, "timeout") == 0;
}

int sleep_aov_state_needs_heal(const char *state)
{
    return state && (strcmp(state, "timeout") == 0 ||
                     strcmp(state, "unsupported") == 0);
}

int sleep_usb_bind_on_wake(int usb_on_motion, const char *aov_state)
{
    if (!usb_on_motion || !aov_state)
    {
        return 0;
    }
    return strcmp(aov_state, "motion") == 0 ||
           strcmp(aov_state, "alwayson_motion") == 0;
}

int sleep_usb_wait_result(int bound, int want_bound, unsigned int elapsed_ms,
                          unsigned int timeout_ms)
{
    if (!!bound == !!want_bound)
    {
        return 1;
    }
    /* timeout_ms == 0 keeps the old fire-and-forget behaviour: the predicate
     * is checked once and an unmet predicate counts as a timeout. */
    if (timeout_ms == 0 || elapsed_ms >= timeout_ms)
    {
        return -1;
    }
    return 0;
}

const char *sleep_usb_wait_name(int result)
{
    if (result == 1)
    {
        return "done";
    }
    if (result == 0)
    {
        return "pending";
    }
    if (result == -1)
    {
        return "timeout";
    }
    return "error";
}

unsigned int sleep_default_usb_wait_timeout_ms(void)
{
    return 2000;
}

sleep_sd_gate sleep_sd_off_gate(int mounted, int clip_busy, int update_busy)
{
    if (!mounted)
    {
        return SLEEP_SD_GATE_NOT_MOUNTED;
    }
    if (update_busy)
    {
        return SLEEP_SD_GATE_UPDATE;
    }
    if (clip_busy)
    {
        return SLEEP_SD_GATE_CLIP_BUSY;
    }
    return SLEEP_SD_GATE_OK;
}

const char *sleep_sd_off_gate_name(sleep_sd_gate gate)
{
    switch (gate)
    {
    case SLEEP_SD_GATE_NOT_MOUNTED:
        return "not_mounted";
    case SLEEP_SD_GATE_CLIP_BUSY:
        return "clip_busy";
    case SLEEP_SD_GATE_UPDATE:
        return "update";
    default:
        return "ok";
    }
}

unsigned int sleep_default_wake_interval(int aov_available)
{
    /* The product profile keeps its historical 10 s cadence; the AOV profile
     * samples the MCU every 2 s. */
    return aov_available ? 2 : 10;
}

unsigned int sleep_default_heartbeat_interval(int aov_available)
{
    return aov_available ? 300 : 0;
}