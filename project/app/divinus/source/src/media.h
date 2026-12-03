#pragma once

#define AUD_RING_CAP (1 << 16) /* 64 KB, roughly 0.7 s of 48 kHz mono */
#define AUD_FRAME_MAX 16384    /* largest frame any HAL produces */

#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <unistd.h>

#include "app_config.h"
#include "error.h"
#include "hal/globals.h"
#include "hal/ringbuf.h"
#include "hal/types.h"
#include "http_post.h"
#include "jpeg.h"
#include "lib/shine/layer3.h"
#include "rtmp.h"
#include "rtsp/rtsp_server.h"
#include "server.h"
#include "stream.h"

extern rtsp_handle rtspHandle;

int sdk_start(void);
int sdk_stop(void);

/* AOV fast-resume park (KI-072).  The platform-neutral wrappers keep main.c
 * free of HAL conditionals; non-RV1106 platforms return EXIT_FAILURE. */
int media_aiq_pause_available(void);
int media_aiq_pause(int single);
int media_aiq_resume(void);
int media_aiq_motion_detect(int enable);
int media_pipeline_drain(int timeout_ms);
int media_pipeline_wake_frame(void);

int media_start(void);
void media_stop(void);
/* True when at least one streaming destination (UDP or RTMP) is active. */
int media_stream_active(void);

void request_idr(int index);
void set_grayscale(bool active);
int take_next_free_channel(bool mainLoop);
int channel_by_role(int role);

int media_substream_enable(void);
int media_substream_disable(void);
/* Result of media_apply_eptz()/media_apply_rotation(): the stored settings
 * either already match the live channel, or the target channel is not
 * running, or the change needs a channel start (graceful app restart). */
#define MEDIA_APPLY_OK            0
#define MEDIA_APPLY_NO_TARGET     1
#define MEDIA_APPLY_NEEDS_RESTART 2
#define MEDIA_APPLY_FAILED       -1
#define MEDIA_APPLY_BAD_SIZE     -2

int media_apply_eptz(void);
void media_eptz_last(int *chn, int *x, int *y, int *w, int *h, int *rc);
void media_eptz_bind_result(int rc);
int media_apply_rotation(void);
void media_rotate_last(int *enable, int *stream, int *angle);
int media_apply_aiisp(void);
int media_apply_iq(const char *main, const char *sub, const char *file);
/* True between a successful sdk_start() and sdk_stop(); the HTTP server stays
 * up across the in-process media pseudo-sleep, so live VENC endpoints must
 * refuse to touch a torn-down pipeline. */
int media_is_running(void);
int media_apply_venc_extras(void);
/* Apply GOP/bitrate/RC mode/FPS on the running main and/or sub channels.
 * Recreates nothing; requests an IDR after each successful update so the new
 * parameters and SPS reach the current viewers. */
int media_apply_venc_rc(void);
/* Live VPSS/VENC resize for MAIN or SUB: channel, rate/fps, box canvases,
 * text OSD anchors, mp4 header and the event ring.  Refuses a size above the
 * VPSS group (MEDIA_APPLY_BAD_SIZE) and returns MEDIA_APPLY_NO_TARGET when the
 * channel is not running. */
int media_apply_resolution(int role, unsigned int width, unsigned int height);

int create_channel(char index, short width, short height, char framerate, char jpeg);
int bind_channel(char index, char framerate, char jpeg);
int unbind_channel(char index, char jpeg);
int media_video_disable(char index, char jpeg);

void media_audio_disable(void);
int media_audio_enable(void);
int media_mjpeg_disable(void);
int media_mjpeg_enable(void);
int media_mp4_disable(void);
int media_mp4_enable(void);

void rtsp_latch_audio_codec(void);
