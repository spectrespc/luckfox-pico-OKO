#pragma once

#include <libgen.h>
#include <linux/limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "hal/config.h"
#include "hal/support.h"
#include "region.h"
#include "sleep_logic.h"

struct AppConfig {
    // [system]
    char sensor_config[128];
    unsigned short web_port;
    char web_whitelist[4][256];
    bool web_enable_auth;
    char web_auth_user[32];
    char web_auth_pass[32];
    bool web_auth_skiplocal;
    bool web_enable_static;
    unsigned int isp_thread_stack_size;
    unsigned int venc_stream_thread_stack_size;
    unsigned int web_server_thread_stack_size;
    unsigned int watchdog;
    /* OKO: NTP control (WebUI Network section).  An empty server means "use
     * the distribution configuration" (usually /etc/ntp.conf). */
    bool ntp_enable;
    char ntp_server[128];
    /* OKO: IANA time zone installed under /usr/share/zoneinfo/uclibc.  S20okotz
     * applies it to /etc/TZ at boot; /api/time updates it at runtime. */
    char tz[64];

    // [night_mode]
    bool night_mode_enable;
    unsigned int ir_cut_pin1;
    unsigned int ir_cut_pin2;
    unsigned int ir_led_pin;
    unsigned int ir_sensor_pin;
    unsigned int check_interval_s;
    unsigned int pin_switch_delay_us;
    char adc_device[128];
    hal_light night_lamp;
    int adc_threshold;

    // [isp]
    bool mirror;
    bool flip;
    int antiflicker;

    // [osd]
    bool osd_enable;

    // [mdns]
    bool mdns_enable;

    // [onvif]
    bool onvif_enable;
    bool onvif_enable_auth;
    char onvif_auth_user[32];
    char onvif_auth_pass[32];

    // [rtsp]
    bool rtsp_enable;
    bool rtsp_enable_auth;
    char rtsp_auth_user[32];
    char rtsp_auth_pass[32];
    int rtsp_port;
    char rtsp_audio_codec[8];   /* pcma (G.711A), pcmu (G.711U) or mp3 */

    // [record]
    bool record_enable;
    bool record_continuous;
    char record_filename[128];
    char record_path[128];
    int record_segment_duration;
    int record_segment_size;
    bool record_sub;                    /* source: main (false) or sub (true) */
    unsigned long long record_max_bytes; /* ring quota, 0 = unlimited */
    unsigned int record_min_free_mb;

    // [eptz]
    bool eptz_enable;
    unsigned char eptz_stream;          /* 0 main, 1 sub */
    unsigned short eptz_x, eptz_y, eptz_w, eptz_h;

    // [rotate]
    bool rotate_enable;
    unsigned char rotate_stream;
    unsigned short rotate_angle;        /* 0, 90, 180, 270 */

    // [venc]
    bool venc_smartp;
    unsigned char venc_vir_idr;
    bool venc_svc;
    bool venc_motion_deblur;
    unsigned char venc_min_qp, venc_max_qp, venc_min_iqp, venc_max_iqp;
    /* live: change width/height on the running channel; restart: rebuild it
     * (the verified default until the live resize soak passes). */
    bool venc_resolution_live;

    // [substream]
    bool substream_enable;
    bool substream_codecH265;
    unsigned int substream_mode;
    unsigned int substream_width;
    unsigned int substream_height;
    unsigned int substream_fps;
    unsigned int substream_gop;
    unsigned int substream_profile;
    unsigned int substream_bitrate;
    char substream_path[32];

    // [aiisp]
    int aiisp_enable;                   /* hal_aiisp_mode */
    char aiisp_model_dir[128];
    unsigned int aiisp_buf_cnt;
    unsigned int aiisp_fps_enabled;
    unsigned int aiisp_fps_disabled;

    // [ivs]
    bool ivs_enable;
    unsigned int ivs_mode;
    unsigned int ivs_width;
    unsigned int ivs_height;
    unsigned int ivs_sensitivity;
    unsigned int ivs_md_interval;
    unsigned int ivs_od_interval;
    unsigned int ivs_od_percent;
    unsigned int ivs_min_area;          /* motion area threshold, % of frame; 0 = off */
    bool ivs_act_http_post;
    bool ivs_act_record;
    bool ivs_act_osd;
    unsigned int ivs_record_seconds;
    bool ivs_record_sub;
    bool ivs_boxes;                     /* motion/OD rectangles on the stream */
    bool ivs_boxes_live;                /* false = the switch is applied by a restart */

    // [yolo]
    bool yolo_enable;
    unsigned int yolo_source;           /* 0 vi1, 1 vpss3, 2 vi0 */
    unsigned int yolo_runtime;          /* 1 = librknnmrt.so, 2 = librknnmrt2.so */
    unsigned int yolo_convert;          /* 0 = CPU, 1 = RGA (im2d fd) */
    bool yolo_boxes;                    /* draw detection boxes on the OSD */
    char yolo_model_dir[128];
    char yolo_model[192];
    unsigned int yolo_input_width;
    unsigned int yolo_input_height;
    unsigned int yolo_fps;
    double yolo_conf_threshold;
    double yolo_nms_threshold;
    unsigned int yolo_classes;
    unsigned int yolo_pre_seconds;
    unsigned int yolo_post_seconds;
    unsigned int yolo_max_frames;

    // [focus]
    bool focus_enable;
    unsigned int focus_fps;
    unsigned int focus_mode;            /* 0 full, 1 roi */
    unsigned int focus_roi_x, focus_roi_y, focus_roi_w, focus_roi_h;
    bool focus_skip_highlit;
    bool focus_motor;
    char focus_device[64];
    unsigned int focus_address;
    unsigned int focus_speed;
    int focus_min_pos, focus_max_pos;
    unsigned int focus_home_margin;     /* steps past zero for homing      */
    unsigned int focus_zoom_speed;
    int focus_zoom_min_pos, focus_zoom_max_pos;
    unsigned int af_coarse;             /* coarse AF step, 10..500 steps   */
    unsigned int af_fine;               /* fine AF step, 1..200 steps      */
    unsigned int af_patience;           /* misses before stopping, 1..10   */
    unsigned int af_settle_ms;          /* stats settle after a move       */
    unsigned int af_timeout_s;          /* whole search timeout            */
    unsigned int af_min_gain_pct;       /* required gain over the start    */

    // [motor] — STM8 focus/zoom controller idle behaviour
    bool motor_sleep_enable;            /* I2C-idle sleep around suspend   */
    unsigned int motor_sleep_idle_s;    /* silent time before Halt, 1..60  */

    // [flash]
    bool flash_enable;
    unsigned int flash_max_bytes;

    // [update]
    bool update_enable;
    unsigned int update_max_package_mb;
    bool update_allow_insecure_url;

    // [iq]
    char iq_main_scene[32];
    char iq_sub_scene[32];
    char iq_file[128];

    // [hdr]
    unsigned int hdr_mode;              /* 0 normal, 1 hdr2, 2 hdr3 */
    unsigned int hdr_apply;             /* 0 auto, 1 dyn, 2 restart */

    // [osd] extended
    bool osd_scope_all;

    // [stream]
    bool stream_enable;
    unsigned short stream_udp_srcport;
    /* One slot more than the parse limit: parse_list() terminates the list by
     * writing stream_dests[count], so count may be 4. */
    char stream_dests[5][256];

    // [audio]
    bool audio_enable;
    unsigned int audio_bitrate;
    int audio_gain;
    unsigned int audio_srate;

    // [mp4]
    bool mp4_enable;
    bool mp4_codecH265;
    unsigned int mp4_mode;
    unsigned int mp4_fps;
    unsigned int mp4_gop;
    unsigned int mp4_width;
    unsigned int mp4_height;
    unsigned int mp4_profile;
    unsigned int mp4_bitrate;

    // [jpeg]
    bool jpeg_enable;
    unsigned int jpeg_width;
    unsigned int jpeg_height;
    unsigned int jpeg_qfactor;

    // [mjpeg]
    bool mjpeg_enable;
    unsigned int mjpeg_mode;
    unsigned int mjpeg_fps;
    unsigned int mjpeg_width;
    unsigned int mjpeg_height;
    unsigned int mjpeg_bitrate;
    unsigned int mjpeg_qfactor;

    // [http_post]
    bool http_post_enable;
    char http_post_host[128];
    char http_post_url[128];
    char http_post_login[128];
    char http_post_password[128];
    unsigned int http_post_width;
    unsigned int http_post_height;
    unsigned int http_post_qfactor;
    unsigned int http_post_interval;
    /* Web receiver UI link; empty means "build it from http_post.host". */
    char http_post_receiver_url[256];

    // [mqtt] — MQTT 3.1.1 publisher for events and oko-ec telemetry
    bool mqtt_enable;
    char mqtt_host[128];
    char mqtt_login[128];
    char mqtt_password[128];
    char mqtt_topic_prefix[64];
    /* Empty means "derive from mdns_hostname()" (oko-xxxx). */
    char mqtt_client_id[64];
    unsigned int mqtt_keepalive_s;
    unsigned int mqtt_telemetry_interval_s;
    bool mqtt_publish_events;
    bool mqtt_publish_telemetry;

    // [event_clip]
    bool event_clip_enable;
    unsigned int event_clip_pre_seconds;
    unsigned int event_clip_post_seconds;
    unsigned long long event_clip_max_bytes;

    // [sleep] — OKO camera sleep (deep suspend + PMU timeout wake)
    bool sleep_enable;
    bool sleep_pmu_timer_wake;  /* program 0xff300048 before suspend */
    bool sleep_aov_mcu;         /* legacy switch; mode != off is the source */
    sleep_aov_mode sleep_aov_mode; /* off|proxy|alwayson|bipc */
    bool sleep_aov_keep_isp;    /* keep CSI/ISP streaming across suspend */
    /* Unbind the USB host before mem and bring it back only on a motion
     * wake: the HCD loses power in deep suspend and re-enumerates the hub
     * and the WiFi dongle on every resume (measured 2.06 s of 2.22 s). */
    bool sleep_usb_on_motion;
    /* How long to wait for the sysfs bind/unbind to take effect; 0 keeps the
     * old fire-and-forget behaviour. */
    unsigned int sleep_usb_bind_timeout_ms;
    /* Detach the microSD controller before mem and remount on resume.
     * Off by default: the recorder, event clips and OTA use the card. */
    bool sleep_sd_off;
    unsigned int sleep_idle_timeout_s;
    unsigned int sleep_wake_interval_s;
    unsigned int sleep_wake_check_s;
    unsigned int sleep_pmu_timeout_hz;  /* PMU timeout clock: 32768 ticks/s */
    /* Heartbeat snapshot: one proof-of-life JPEG before a quiet re-suspend. */
    bool sleep_heartbeat;
    unsigned int sleep_heartbeat_interval_s;  /* 0 = every quiet cycle */
    unsigned int sleep_heartbeat_retries;     /* send attempts, 0..10 */
    /* Resume strategy; exec is the product default.  live/stopstart/aiq are
     * AOV-profile experiments (see KNOWN_ISSUES KI-072). */
    sleep_fast_resume_mode sleep_fast_resume;
};

extern struct AppConfig app_config;
enum ConfigError app_config_parse(void);
void app_config_restore(void);
int app_config_save(void);
/* Coalesces live VENC updates (30 s) and flushes the last state before exec. */
int app_config_save_debounced(void);
int app_config_flush(void);
/* OKO: path of the config file that app_config_open() would use right now. */
void app_config_path(char *out, size_t size);
/* OKO: write the in-memory configuration as YAML to an already open stream. */
void app_config_dump(FILE *file);
/* OKO: replace the configuration file with an uploaded copy.  The current
 * file is rotated to divinus.yaml.bak exactly like app_config_save() does,
 * so a file that no longer parses can be rolled back at startup. */
int app_config_replace(const char *data, size_t len);
