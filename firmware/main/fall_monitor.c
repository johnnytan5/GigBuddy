#include "fall_monitor.h"

#include <math.h>
#include "bsp/esp_mosaico.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "fall_detect.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gigbuddy_client.h"
#include "network.h"
#include "screen_poll.h"
#include "ui.h"

#define TAG "GB_FALL"

static void report_fall(void)
{
    bool online = gb_api_configured() && network_is_connected() && network_time_ready();
    if (bsp_display_lock(-1)) {
        ui_fall_detected(online);
        bsp_display_unlock();
    }
    for (int i = 0; i < 3; ++i) {
        if (bsp_motor_set(true) != ESP_OK) break;
        vTaskDelay(pdMS_TO_TICKS(200));
        if (bsp_motor_set(false) != ESP_OK) break;
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    if (online) {
        screen_poll_after_fall();
        /* The server may already have started the countdown if this request times out. */
        if (gb_post_fall() != ESP_OK && bsp_display_lock(-1)) {
            ui_fall_delivery_unknown();
            bsp_display_unlock();
        }
    }
}

static void sample_task(void *arg)
{
    (void)arg;
    fall_detector_t detector;
    fall_config_t config = fall_config_default();
    fall_detect_init(&detector, config);
    TickType_t next = xTaskGetTickCount();
    int64_t last_ms = 0;
    for (;;) {
        vTaskDelayUntil(&next, pdMS_TO_TICKS(20));
        int64_t now = esp_timer_get_time() / 1000;
        float x, y, z;
        /* A gap in I2C samples is not evidence of free fall or stillness. */
        if (now - last_ms > 100) {
            fall_detect_init(&detector, config);
            next = xTaskGetTickCount();
        }
        last_ms = now;
        if (bsp_imu_get_accel(&x, &y, &z) != ESP_OK) {
            fall_detect_init(&detector, config);
            vTaskDelay(pdMS_TO_TICKS(250));
            continue;
        }
#if CONFIG_GIGBUDDY_IMU_LOG
        static int samples;
        if (++samples % 5 == 0) ESP_LOGI(TAG, "accel=%.3f g", sqrtf(x*x + y*y + z*z));
#endif
        if (fall_detect_feed(&detector, x, y, z, now)) {
            ESP_LOGI(TAG, "Possible fall");
            report_fall();
        }
    }
}

esp_err_t fall_monitor_start(void)
{
    esp_err_t err = bsp_imu_init();
    if (err != ESP_OK) return err;
    bsp_imu_config_t config = BSP_IMU_CONFIG_DEFAULT();
    config.accel_odr = BMI2_ACC_ODR_50HZ;
    config.accel_range = BMI2_ACC_RANGE_8G;
    err = bsp_imu_start(&config);
    if (err == ESP_OK && xTaskCreate(sample_task, "gb_imu", 10 * 1024, NULL, 4, NULL) != pdPASS)
        err = ESP_ERR_NO_MEM;
    if (err != ESP_OK) bsp_imu_deinit();
    return err;
}
