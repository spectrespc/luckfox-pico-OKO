#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include "mp4.h"

/* Recursive: record.c and server.c already hold mp4_mtx while calling the
 * mp4_get_*()/mp4_set_state() helpers, which take it again.  A plain mutex
 * self-deadlocks the VENC thread on the first recording fragment (0-byte
 * segment, HTTP server stuck). */
pthread_mutex_t mp4_mtx = PTHREAD_RECURSIVE_MUTEX_INITIALIZER_NP;

/* chk_err returns straight from the function; these paths hold mp4_mtx. */
#define MP4_CHK_ERR()                                                          \
    do {                                                                       \
        if (err != BUF_OK) {                                                   \
            printf("Error buf: %s     %s(...)    %s:%d\n",                    \
                buf_error_to_str(err), __func__, __FILE__, __LINE__);          \
            pthread_mutex_unlock(&mp4_mtx);                                    \
            return err;                                                        \
        }                                                                      \
    } while (0)

uint32_t default_sample_size = 40000;
uint32_t last_fragment_duration, timescale;
uint64_t last_vid_tstamp;
uint32_t vid_duration;

unsigned int aud_samplerate = 0;
unsigned short aud_bitrate = 0;
char aud_channels = 0, aud_codec = 0, vid_framerate = 30;
short vid_width = 1920, vid_height = 1080;

char buf_pps[128];
uint16_t buf_pps_len = 0;
char buf_sps[128];
uint16_t buf_sps_len = 0;
char buf_vps[128];
uint16_t buf_vps_len = 0;
struct BitBuf buf_aud;
struct BitBuf buf_header;
struct BitBuf buf_mdat;
struct BitBuf buf_moof;

enum BufError create_header(char is_h265) {
    if (buf_header.offset > 0)
        return BUF_OK;
    if (buf_sps_len == 0)
        return BUF_OK;
    if (buf_pps_len == 0)
        return BUF_OK;
    if (is_h265 && buf_vps_len == 0)
        return BUF_OK;

    struct MoovInfo moov_info;
    memset(&moov_info, 0, sizeof(struct MoovInfo));
    moov_info.audio_codec = aud_codec;
    moov_info.audio_bitrate = aud_bitrate;
    moov_info.audio_channels = aud_channels;
    moov_info.audio_samplerate = aud_samplerate;
    moov_info.is_h265 = is_h265 & 1;
    moov_info.profile_idc = 100;
    moov_info.level_idc = 41;
    moov_info.width = vid_width;
    moov_info.height = vid_height;
    moov_info.horizontal_resolution = 0x00480000; // 72 dpi
    moov_info.vertical_resolution = 0x00480000;   // 72 dpi
    moov_info.creation_time = 0;
    timescale = default_sample_size * vid_framerate;
    moov_info.timescale = timescale;
    moov_info.sps = buf_sps;
    moov_info.sps_length = buf_sps_len;
    moov_info.pps = buf_pps;
    moov_info.pps_length = buf_pps_len;
    moov_info.vps = buf_vps;
    moov_info.vps_length = buf_vps_len;

    buf_aud.offset = 0;
    buf_header.offset = 0;
    enum BufError err = write_header(&buf_header, &moov_info);
    chk_err return BUF_OK;
}

void mp4_set_config(short width, short height, char framerate, char acodec,
    unsigned short bitrate, char channels, unsigned int srate) {
    /* A new stream configuration (codec, size) invalidates the cached header
     * and parameter sets; without this a codec switch keeps sending the old one.
     * The live resize updates it while the stream thread may still be writing
     * SPS/PPS, so every setter shares mp4_mtx. */
    pthread_mutex_lock(&mp4_mtx);
    buf_header.offset = 0;
    buf_sps_len = buf_pps_len = buf_vps_len = 0;
    last_vid_tstamp = 0;
    vid_duration = default_sample_size;
    vid_width = width;
    vid_height = height;
    vid_framerate = framerate;
    aud_codec = acodec;
    aud_bitrate = bitrate;
    aud_channels = channels;
    aud_samplerate = srate;
    pthread_mutex_unlock(&mp4_mtx);
}

void mp4_set_sps(const char *nal_data, const uint32_t nal_len, char is_h265) {
    pthread_mutex_lock(&mp4_mtx);
    buf_sps_len = MIN(nal_len, (uint32_t)sizeof(buf_sps));
    memcpy(buf_sps, nal_data, buf_sps_len);
    create_header(is_h265);
    pthread_mutex_unlock(&mp4_mtx);
}

void mp4_set_pps(const char *nal_data, const uint32_t nal_len, char is_h265) {
    pthread_mutex_lock(&mp4_mtx);
    buf_pps_len = MIN(nal_len, (uint32_t)sizeof(buf_pps));
    memcpy(buf_pps, nal_data, buf_pps_len);
    create_header(is_h265);
    pthread_mutex_unlock(&mp4_mtx);
}

void mp4_set_vps(const char *nal_data, const uint32_t nal_len) {
    pthread_mutex_lock(&mp4_mtx);
    buf_vps_len = MIN(nal_len, (uint32_t)sizeof(buf_vps));
    memcpy(buf_vps, nal_data, buf_vps_len);
    create_header(1);
    pthread_mutex_unlock(&mp4_mtx);
}

void mp4_set_timestamp(uint64_t tstamp) {
    if (!tstamp) return;

    pthread_mutex_lock(&mp4_mtx);
    if (last_vid_tstamp && tstamp > last_vid_tstamp && timescale) {
        uint32_t duration = ((tstamp - last_vid_tstamp) * timescale) / 1000000;
        if (duration) vid_duration = duration;
    }
    last_vid_tstamp = tstamp;
    pthread_mutex_unlock(&mp4_mtx);
}

enum BufError mp4_set_slice(const char *nal_data, const uint32_t nal_len,
    char is_iframe) {
    uint64_t aud_ticks = 0;
    enum BufError err;

    pthread_mutex_lock(&mp4_mtx);
    struct SampleInfo samples_info[2];
    memset(samples_info, 0, sizeof(samples_info));
    samples_info[0].size = nal_len + 4; // add size of sample
    samples_info[0].duration = vid_duration;
    samples_info[0].flags = is_iframe ? 0 : 65536;
    samples_info[1].size = buf_aud.offset;
    if (aud_bitrate > 0 && buf_aud.offset > 0) {
        aud_ticks = ((uint64_t)(buf_aud.offset << 3) * timescale) /
            (aud_bitrate * 1000);
        samples_info[1].duration = (uint32_t)aud_ticks;
        last_fragment_duration = MAX(samples_info[1].duration, samples_info[0].duration);
    } else {
        samples_info[1].duration = 0;
        last_fragment_duration = samples_info[0].duration;
    }

    buf_moof.offset = 0;
    err = write_moof(
        &buf_moof, 0, 0, 0, default_sample_size, samples_info,
        1, samples_info + 1, 1);
    MP4_CHK_ERR();

    buf_mdat.offset = 0;
    err = write_mdat(&buf_mdat, nal_data, nal_len,
        buf_aud.buf, buf_aud.offset);
    MP4_CHK_ERR();

    buf_aud.offset = 0;
    pthread_mutex_unlock(&mp4_mtx);
    return BUF_OK;
}

enum BufError mp4_ingest_audio(const char *data, const uint32_t len) {
    enum BufError err;

    pthread_mutex_lock(&mp4_mtx);
    err = put(&buf_aud, data, len);
    MP4_CHK_ERR();
    pthread_mutex_unlock(&mp4_mtx);
    return BUF_OK;
}

enum BufError mp4_set_state(struct Mp4State *state) {
    enum BufError err;

    pthread_mutex_lock(&mp4_mtx);
    if (pos_sequence_number > 0)
        err = put_u32_be_to_offset(
            &buf_moof, pos_sequence_number, state->sequence_number);
    MP4_CHK_ERR();
    if (pos_base_data_offset > 0) err = put_u64_be_to_offset(
        &buf_moof, pos_base_data_offset, state->base_data_offset);
    MP4_CHK_ERR();
    if (pos_audio_media_decode_time > 0) err = put_u64_be_to_offset(
        &buf_moof, pos_audio_media_decode_time,
        state->base_media_decode_time);
    MP4_CHK_ERR();
    if (pos_video_media_decode_time > 0) err = put_u64_be_to_offset(
        &buf_moof, pos_video_media_decode_time,
        state->base_media_decode_time);
    MP4_CHK_ERR();
    state->sequence_number++;
    state->base_data_offset += buf_moof.offset + buf_mdat.offset;
    if (last_vid_tstamp)
        state->base_media_decode_time += vid_duration;
    else
        state->base_media_decode_time += last_fragment_duration;
    pthread_mutex_unlock(&mp4_mtx);
    return BUF_OK;
}

enum BufError mp4_get_header(struct BitBuf *ptr) {
    pthread_mutex_lock(&mp4_mtx);
    ptr->buf = buf_header.buf;
    ptr->size = buf_header.size;
    ptr->offset = buf_header.offset;
    pthread_mutex_unlock(&mp4_mtx);
    return BUF_OK;
}

enum BufError mp4_get_mdat(struct BitBuf *ptr) {
    pthread_mutex_lock(&mp4_mtx);
    ptr->buf = buf_mdat.buf;
    ptr->size = buf_mdat.size;
    ptr->offset = buf_mdat.offset;
    pthread_mutex_unlock(&mp4_mtx);
    return BUF_OK;
}

enum BufError mp4_get_moof(struct BitBuf *ptr) {
    pthread_mutex_lock(&mp4_mtx);
    ptr->buf = buf_moof.buf;
    ptr->size = buf_moof.size;
    ptr->offset = buf_moof.offset;
    pthread_mutex_unlock(&mp4_mtx);
    return BUF_OK;
}
