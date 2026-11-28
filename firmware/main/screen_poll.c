#include "screen_poll.h"

#include <stdlib.h>
#include <string.h>

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "gigbuddy_client.h"
#include "network.h"
#include "session.h"

#define TAG "SCREEN_POLL"
#define JSON_CAP 4096

static SemaphoreHandle_t lock;
static screen_view_t latest;
static bool fresh;
static int version;

void screen_poll_inject(const screen_view_t *view)
{
    xSemaphoreTake(lock, portMAX_DELAY);
    latest = *view;
    fresh = true;
    xSemaphoreGive(lock);
}

bool screen_poll_take(screen_view_t *out)
{
    if (!lock || xSemaphoreTake(lock, 0) != pdTRUE) {
        return false;
    }
    bool got = fresh;
    if (got) {
        *out = latest;
        fresh = false;
    }
    xSemaphoreGive(lock);
    return got;
}

static void poll_task(void *arg)
{
    (void)arg;
    char *json = malloc(JSON_CAP);
    screen_view_t *view = malloc(sizeof(*view));
    for (;;) {
        bool active = session_requested();
        if (json && view && network_is_connected()) {
            int status = 0;
            if (gb_get_screen(version, json, JSON_CAP, &status) == ESP_OK && status == 200) {
                if (screen_parse(json, view)) {
                    version = view->version;
                    screen_poll_inject(view);
                    ESP_LOGI(TAG, "view kind=%d version=%d", view->kind, view->version);
                } else {
                    ESP_LOGW(TAG, "unparseable screen JSON");
                }
            }
        }
        vTaskDelay(pdMS_TO_TICKS(active ? 1000 : 5000));
    }
}

void screen_poll_start(void)
{
    lock = xSemaphoreCreateMutex();
    xTaskCreate(poll_task, "screen_poll", 6144, NULL, 3, NULL);
}
