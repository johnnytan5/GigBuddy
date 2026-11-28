#include "imu.h"

#include <math.h>
#include <string.h>

#include "bsp/esp_mosaico.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "fall_detect.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gigbuddy_client.h"
#include "screen_poll.h"
#include "sdkconfig.h"

#define TAG "IMU"
#define PERIOD_MS 20

static void vibrate(int pulses)
{
    for (int i = 0; i < pulses; ++i) {
        bsp_motor_set(true);
        vTaskDelay(pdMS_TO_TICKS(200));
        bsp_motor_set(false);
        vTaskDelay(pdMS_TO_TICKS(150));
    }
}

static void on_fall(void)
{
    ESP_LOGW(TAG, "Fall detected");
    screen_view_t alert = {.kind = VIEW_ALERT, .seconds = 15};
    snprintf(alert.text, sizeof(alert.text), "Are you OK? Tap if you are OK");
    screen_poll_inject(&alert); /* show it now, even before the server answers */
    vibrate(3);
    esp_err_t r = gb_post_fall();
    if (r != ESP_OK) {
        ESP_LOGE(TAG, "POST /fall failed: %s", esp_err_to_name(r));
    }
}

static void imu_task(void *arg)
{
    (void)arg;
    bsp_imu_config_t config = BSP_IMU_CONFIG_DEFAULT();
    config.accel_range = BMI2_ACC_RANGE_8G; /* impacts exceed the 4 g default */
    if (bsp_imu_init() != ESP_OK || bsp_imu_start(&config) != ESP_OK) {
        ESP_LOGE(TAG, "BMI270 unavailable; fall detection off");
        vTaskDelete(NULL);
        return;
    }
    if (bsp_motor_init() != ESP_OK) {
        ESP_LOGW(TAG, "vibration motor unavailable");
    }
    fall_detector_t detector;
    fall_detect_init(&detector, fall_config_default());
    ESP_LOGI(TAG, "Fall detection running at %d Hz", 1000 / PERIOD_MS);
    TickType_t wake = xTaskGetTickCount();
    int log_div = 0;
    for (;;) {
        float x, y, z;
        if (bsp_imu_get_accel(&x, &y, &z) == ESP_OK) {
#if CONFIG_GIGBUDDY_IMU_LOG
            if (++log_div % 5 == 0) { /* 10 Hz |a| trace for threshold tuning */
                ESP_LOGI(TAG, "|a|=%.2f", sqrtf(x * x + y * y + z * z));
            }
#else
            (void)log_div;
#endif
            if (fall_detect_feed(&detector, x, y, z, esp_timer_get_time() / 1000)) {
                on_fall();
                wake = xTaskGetTickCount();
            }
        }
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(PERIOD_MS));
    }
}

void imu_start(void)
{
    xTaskCreate(imu_task, "gb_imu", 4096, NULL, 4, NULL);
}
