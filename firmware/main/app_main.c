#include "app_state.h"
#include "screen_poll.h"
#include "fall_monitor.h"
#include "device_power.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "media.h"
#include "network.h"
#include "nvs_flash.h"
#include "session.h"
#include "ui.h"
#include "usb_audio.h"
#include "usb_console.h"
#ifdef CONFIG_ESP_IRIS_TRANSPORT_USB
#include "esp_iris.h"
#include "iris_ota_support.h"
#endif

static void log_heap(const char *stage)
{
    ESP_LOGI("APP", "%s: internal free=%u largest=%u, DMA free=%u largest=%u", stage,
             (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
             (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
             (unsigned)heap_caps_get_free_size(MALLOC_CAP_DMA),
             (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_DMA));
}

void app_main(void)
{
#ifdef CONFIG_ESP_IRIS_TRANSPORT_USB
    ESP_ERROR_CHECK_WITHOUT_ABORT(esp_iris_boot_probe());
#else
    usb_console_init();
#endif
    esp_err_t result = nvs_flash_init();
    if (result != ESP_OK) {
        ESP_LOGE("APP", "NVS init failed (%s); existing NVS was not erased", esp_err_to_name(result));
        return;
    }

#ifdef CONFIG_ESP_IRIS_TRANSPORT_USB
    iris_ota_support_start();
#endif
    log_heap("Startup heap");
    bool degraded = false;
    result = ui_init();
    bool display_ready = result == ESP_OK;
    if (result != ESP_OK) {
        ESP_LOGE("APP", "Display initialization failed: %s", esp_err_to_name(result));
        degraded = true;
    }

    result = media_init();
    if (result != ESP_OK) {
        ESP_LOGE("APP", "Media/AEC initialization failed: %s", esp_err_to_name(result));
        degraded = true;
    }
#ifndef CONFIG_ESP_IRIS_TRANSPORT_USB
    result = usb_audio_init();
    if (result != ESP_OK) {
        ESP_LOGE("APP", "USB audio initialization failed: %s", esp_err_to_name(result));
        degraded = true;
    }
#endif

    /* Hardware DMA resources are initialized before Wi-Fi's RX/TX buffers.
     * A module failure still allows Wi-Fi provisioning to start. */
    log_heap("Pre-network heap");
    ESP_LOGI("APP", "Starting Wi-Fi after display, media, and USB initialization");
    result = network_start();
    bool network_ready = result == ESP_OK;
    if (!network_ready) {
        ESP_LOGE("APP", "Wi-Fi initialization failed: %s", esp_err_to_name(result));
        app_set_status(APP_ERROR, "Wi-Fi initialization failed");
        degraded = true;
    } else if (!network_has_credentials()) {
        app_set_status(APP_WAITING_FOR_WIFI, "Waiting for Wi-Fi setup");
        if (display_ready) {
            ui_show_wifi_settings();
        } else {
            ESP_LOGW("APP", "Wi-Fi has no saved credentials; display is unavailable");
        }
    }

    if (network_ready) {
        result = session_init();
        if (result != ESP_OK) {
            ESP_LOGE("APP", "Session task unavailable: %s", esp_err_to_name(result));
            app_set_status(APP_ERROR, "Session task unavailable");
            degraded = true;
        }
    }
    if (display_ready) {
        result = screen_poll_start();
        if (result != ESP_OK) {
            ESP_LOGE("APP", "Job screen task unavailable: %s", esp_err_to_name(result));
            degraded = true;
        }
        result = fall_monitor_start();
        if (result != ESP_OK) {
            ESP_LOGW("APP", "Fall monitor unavailable: %s", esp_err_to_name(result));
        }
        result = device_power_init();
        if (result != ESP_OK) {
            ESP_LOGW("APP", "Power status monitor unavailable: %s", esp_err_to_name(result));
        }
    }
    log_heap("Startup complete heap");
#ifdef CONFIG_ESP_IRIS_TRANSPORT_USB
    if (!degraded) ESP_ERROR_CHECK_WITHOUT_ABORT(esp_iris_mark_healthy());
#endif

    if (degraded) ESP_LOGW("APP", "One or more modules failed to initialize");
}
