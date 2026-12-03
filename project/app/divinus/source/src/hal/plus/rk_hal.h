#pragma once

#include "rk_common.h"
#include "rk_aiq.h"
#include "rk_aud.h"
#include "rk_ivs.h"
#include "rk_mb.h"
#include "rk_rgn.h"
#include "rk_rknn.h"
#include "rk_sys.h"
#include "rk_venc.h"
#include "rk_vi.h"
#include "rk_vpss.h"

#include "../globals.h"
#include "../../fmt/nal.h"

#include <fcntl.h>
#include <pthread.h>
#include <sys/ioctl.h>
#include <sys/select.h>
#include <unistd.h>

extern hal_chnstate rk_state[RK_VENC_CHN_NUM];
extern int (*rk_aud_cb)(hal_audframe*);
extern int (*rk_vid_cb)(char, hal_vidstream*);
extern rk_mb_impl rk_mb;
extern rk_rknn_impl rk_rknn;

/* YOLO frame source: the capture thread pulls NV12 frames from the channel
 * selected by yolo.source.  VI chn1 (selfpath) is the default; VPSS chn3 is
 * the AIISP-processed alternative and VI chn0 is the emergency fallback. */
typedef enum {
    RK_YOLO_SRC_VI1 = 0,
    RK_YOLO_SRC_VPSS3 = 1,
    RK_YOLO_SRC_VI0 = 2
} rk_yolo_source;

int rk_yolo_source_open(rk_yolo_source source, short width, short height);
int rk_yolo_source_frame(rk_common_frame_info *frame, int timeoutMs);
void rk_yolo_source_release(rk_common_frame_info *frame);
void rk_yolo_source_close(void);

/* Dedicated JPEG encoder used for event frames.  It is not bound to a VPSS
 * channel: buffered NV12 frames are pushed with RK_MPI_VENC_SendFrame, which
 * keeps the OSD/region path of the streaming channels untouched. */
int rk_yolo_jpeg_open(short width, short height, int qfactor);
int rk_yolo_jpeg_encode(const void *nv12, hal_jpegdata *jpeg);
void rk_yolo_jpeg_close(void);

void rk_hal_deinit(void);
int rk_hal_init(void);

void rk_audio_deinit(void);
int rk_audio_init(int samplerate);
void *rk_audio_thread(void);

int rk_channel_bind(char index);
int rk_channel_create(char index, short width, short height, char mirror, char flip);
int rk_channel_grayscale(char enable);
int rk_channel_unbind(char index);
/* Live VPSS/VENC resize (<= the VPSS group size), vendor
 * rk_video_set_resolution() sequence; the caller re-applies rate/fps and the
 * region canvases. */
int rk_channel_resize(char index, short width, short height);
/* VPSS group input size (sensor mode); 0/0 before the pipeline exists. */
void rk_video_group_size(short *width, short *height);

int rk_pipeline_create(short width, short height);
void rk_pipeline_destroy(void);

int rk_vpss_set_chn_crop(char channel, hal_crop *crop);
int rk_vpss_set_chn_rotation(char channel, hal_rotation rotation);
int rk_vpss_get_chn_rotation(char channel, hal_rotation *rotation);
int rk_video_set_rotation(char channel, hal_rotation rotation);
int rk_video_apply_extras(char channel, const hal_vidconfig *config);
/* Live rate-control update: reads the channel attribute, replaces only the
 * rate block and writes it back.  The codec, picture size and GOP mode are
 * left untouched, so the running channel and its viewers keep working. */
int rk_video_apply_rc(char channel, const hal_vidconfig *config);
int rk_group_set_aiisp(hal_aiisp_config *config);

int rk_aiq_switch_scene(const char *main, const char *sub);
int rk_aiq_update_iq(const char *file);
int rk_aiq_set_work_mode(int mode);

/* Vendor AOV park (KI-072): pause/resume the vicap stream without a teardown.
 * The motion-detect calls are optional (our librkaiq does not export them). */
int rk_aiq_pause_available(void);
int rk_aiq_pause(int single);
int rk_aiq_resume(void);
int rk_aiq_motion_detect(int enable);
/* Drain the queued VI frames before mem; queue one frame for the wake path. */
int rk_pipeline_drain(int timeout_ms);
int rk_pipeline_wake_frame(void);

int rk_ivs_create(hal_ivs_config *config);
int rk_ivs_set_config(hal_ivs_config *config);
int rk_ivs_get_results(hal_ivs_result *result, int timeoutMs);
void rk_ivs_release_results(void);
void rk_ivs_destroy(void);

int rk_region_create(char handle, hal_rect rect, short opacity);
int rk_region_create2(char handle, hal_rect rect, short opacity,
    int module, int device, int channel);
void rk_region_destroy(char handle);
/* Vendor order: drop text and box overlays before the VENC channel goes. */
void rk_region_destroy_all(void);
int rk_region_setbitmap(int handle, hal_bitmap *bitmap);

/* NN overlay: a single 2BPP region painted by the detector.  Handle 12 stays
 * outside the text OSD range (0..MAX_OSD-1) and below 32, and layer 6 keeps
 * the boxes under the text overlay at layer 7. */
#define RK_RGN_NN_HANDLE 12
#define RK_RGN_NN_LAYER 6
/* BGR-ordered LUT values, like the vendor rkipc NN overlay. */
#define RK_RGN_NN_LUT_PERSON 0x0000FFu
#define RK_RGN_NN_LUT_OTHER 0xFF0000u

/* IVS overlay: a second 2BPP region under the YOLO boxes and the text.  It has
 * its own lifecycle so the two features can be toggled independently. */
#define RK_RGN_IVS_HANDLE 13
#define RK_RGN_IVS_LAYER 5
#define RK_RGN_IVS_LUT_MOTION 0x0000FFu
#define RK_RGN_IVS_LUT_OD 0x00FF00u

int rk_region_nn_supported(void);
int rk_region_nn_create(int width, int height, int layer,
    unsigned int lut0, unsigned int lut1);
int rk_region_nn_begin(void **addr, unsigned int *stridePx,
    unsigned int *width, unsigned int *height);
int rk_region_nn_commit(void);
void rk_region_nn_destroy(void);

int rk_region_ivs_supported(void);
int rk_region_ivs_create(int width, int height, int layer,
    unsigned int lut0, unsigned int lut1);
/* Live Region SetAttr resize (vendor detach -> GetAttr -> SetAttr -> attach);
 * falls back to destroy/create if the vendor call refuses. */
int rk_region_resize(int handle, int width, int height);
int rk_region_nn_resize(int width, int height);
int rk_region_ivs_resize(int width, int height);
int rk_region_ivs_begin(void **addr, unsigned int *stridePx,
    unsigned int *width, unsigned int *height);
int rk_region_ivs_commit(void);
void rk_region_ivs_destroy(void);

/* Serializes the vendor RGN calls.  A paint cycle must hold the lock across
 * begin..paint..commit; create/destroy take it internally. */
void rk_region_overlay_lock(void);
void rk_region_overlay_unlock(void);

int rk_sensor_find_v4l2_endpoint(void);

int rk_video_create(char index, hal_vidconfig *config);
int rk_video_destroy(char index);
int rk_video_destroy_all(void);
void rk_video_request_idr(char index);
int rk_video_snapshot_grab(char index, hal_jpegdata *jpeg);
void *rk_video_thread(void);

int rk_system_calculate_block(short width, short height, rk_common_pixfmt pixFmt,
    unsigned int alignWidth);
void rk_system_deinit(void);
int rk_system_init(char *snrConfig);

int rk_system_identify(void);
