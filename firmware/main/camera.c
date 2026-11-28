#include "camera.h"

#include <stdlib.h>

#include "driver/jpeg_encode.h"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "linux/videodev2.h"
#include "mosaico_module_camera.h"

#define TAG "CAMERA"
#define JPEG_QUALITY 80
#define WARMUP_FRAMES 3 /* let auto-exposure settle before the kept frame */

static mosaico_camera_handle_t camera;
static jpeg_encoder_handle_t encoder;
static uint8_t *jpeg_buf;
static size_t jpeg_cap;

/* Lazy init: the camera board is optional; nothing touches it until the first photo. */
static esp_err_t ensure_ready(void)
{
    if (camera) {
        return ESP_OK;
    }
    mosaico_camera_config_t config = MOSAICO_CAMERA_DEFAULT_CONFIG();
    config.pixel_format = V4L2_PIX_FMT_UYVY;
    ESP_RETURN_ON_ERROR(mosaico_camera_new(&config, &camera), TAG, "no camera board in the left slot?");
    esp_err_t err = mosaico_camera_open(camera);
    mosaico_camera_info_t info = {0};
    if (err == ESP_OK) {
        err = mosaico_camera_get_info(camera, &info);
    }
    if (err == ESP_OK && !encoder) {
        const jpeg_encode_memory_alloc_cfg_t mem = {.buffer_direction = JPEG_ENC_ALLOC_OUTPUT_BUFFER};
        jpeg_buf = jpeg_alloc_encoder_mem(info.frame_buffer_size, &mem, &jpeg_cap);
        const jpeg_encode_engine_cfg_t engine = {.timeout_ms = 1000};
        err = jpeg_buf ? jpeg_new_encoder_engine(&engine, &encoder) : ESP_ERR_NO_MEM;
    }
    if (err != ESP_OK) {
        free(jpeg_buf);
        jpeg_buf = NULL;
        mosaico_camera_del(camera);
        camera = NULL;
        ESP_LOGE(TAG, "camera init failed: %s", esp_err_to_name(err));
    }
    return err;
}

esp_err_t camera_snap_jpeg(const uint8_t **jpeg, size_t *len)
{
    ESP_RETURN_ON_ERROR(ensure_ready(), TAG, "camera not ready");
    ESP_RETURN_ON_ERROR(mosaico_camera_start_stream(camera), TAG, "start stream");
    esp_err_t err = ESP_FAIL;
    uint32_t encoded = 0;
    for (int i = 0; i <= WARMUP_FRAMES; ++i) {
        mosaico_camera_frame_t frame = {0};
        err = mosaico_camera_get_frame(camera, &frame);
        if (err != ESP_OK) {
            break;
        }
        if (i == WARMUP_FRAMES) {
            err = ESP_ERR_NOT_SUPPORTED;
            if (frame.pixel_format == V4L2_PIX_FMT_UYVY && frame.size) {
                const jpeg_encode_cfg_t cfg = {
                    .height = frame.height, .width = frame.width,
                    .src_type = JPEG_ENCODE_IN_FORMAT_YUV422, .sub_sample = JPEG_DOWN_SAMPLING_YUV422,
                    .image_quality = JPEG_QUALITY,
                };
                err = jpeg_encoder_process(encoder, &cfg, frame.data, frame.size, jpeg_buf, jpeg_cap, &encoded);
            }
        }
        mosaico_camera_return_frame(camera, &frame);
    }
    mosaico_camera_stop_stream(camera); /* don't keep the sensor streaming between photos */
    if (err == ESP_OK) {
        *jpeg = jpeg_buf;
        *len = encoded;
        ESP_LOGI(TAG, "snapshot %u bytes", (unsigned)encoded);
    }
    return err;
}
