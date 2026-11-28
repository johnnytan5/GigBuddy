#include "screen_poll.h"

#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include "bsp/esp_mosaico.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "gigbuddy_client.h"
#include "camera.h"
#include "network.h"
#include "session.h"
#include "ui.h"

typedef struct {
    gb_input_t type;
    int version;
    char id[sizeof(((screen_view_t *)0)->id)];
    char *signature;
} screen_input_t;

static QueueHandle_t inputs;
static atomic_bool new_fall;

void screen_poll_after_fall(void)
{
    atomic_store(&new_fall, true);
}

bool screen_submit(gb_input_t type, int version, const char *id, char *signature_json)
{
    if (!inputs || !network_is_connected() || strlen(id) >= sizeof(((screen_input_t *)0)->id))
        return false;
    screen_input_t input = { .type = type, .version = version, .signature = signature_json };
    strcpy(input.id, id);
    return xQueueSend(inputs, &input, 0) == pdTRUE;
}

static void submit(const screen_input_t *input, int visible_version)
{
    char url[sizeof(((screen_view_t *)0)->url)] = "";
    esp_err_t err = ESP_ERR_INVALID_STATE;
    if (input->version == visible_version && network_is_connected()) {
        switch (input->type) {
        case GB_APPROVE: err = gb_post_action("approve", input->id); break;
        case GB_REJECT:  err = gb_post_action("reject", input->id); break;
        case GB_FALL_OK: err = gb_post_action("fall_ok", ""); break;
        case GB_PHOTO: {
            static char uploaded[sizeof(input->id)];
            if (strcmp(uploaded, input->id) == 0) {
                err = ESP_OK;
                break;
            }
            const uint8_t *jpeg;
            size_t len;
            err = camera_snap_jpeg(&jpeg, &len);
            if (err == ESP_OK) err = gb_post_photo(input->id, jpeg, len);
            if (err == ESP_OK) strcpy(uploaded, input->id);
            break;
        }
        case GB_SIGN:    err = gb_post_signature(input->id, input->signature, url, sizeof(url)); break;
        }
    }
    free(input->signature);
    if (bsp_display_lock(-1)) {
        ui_job_result(input->version, err == ESP_OK, url);
        bsp_display_unlock();
    }
}

static void screen_task(void *arg)
{
    (void)arg;
    int version = -1;
    int64_t last_poll = 0, last_full = 0;
    bool resync = true;
    int64_t fast_until = 0;
    for (;;) {
        screen_input_t input;
        if (xQueueReceive(inputs, &input, pdMS_TO_TICKS(100)) == pdTRUE) {
            submit(&input, version);
            last_poll = 0;
        }
        if (!network_is_connected() || !network_time_ready()) {
            resync = true;
            continue;
        }
        int64_t now = esp_timer_get_time();
        if (atomic_exchange(&new_fall, false)) {
            fast_until = now + 20000000;
            last_poll = 0;
        }
        int interval = now < fast_until ? 400000 : session_requested() ? 1000000 : 5000000;
        if (last_poll && now - last_poll < interval) continue;
        last_poll = now;
        /* A restarted server can return version zero for a previously open job. */
        bool full = resync || now - last_full >= 30000000;
        screen_view_t view;
        bool changed;
        esp_err_t err = gb_get_screen(full ? -1 : version, &view, &changed);
        resync = err != ESP_OK;
        if (err != ESP_OK) continue;
        if (full) last_full = now;
        if (changed && (view.version != version || full) && bsp_display_lock(-1)) {
            ui_job_show(&view);
            bsp_display_unlock();
            version = view.version;
        }
    }
}

esp_err_t screen_poll_start(void)
{
    if (!gb_api_configured()) return ESP_OK;
    inputs = xQueueCreate(1, sizeof(screen_input_t));
    if (!inputs) return ESP_ERR_NO_MEM;
    if (xTaskCreate(screen_task, "gb_screen", 10 * 1024, NULL, 4, NULL) == pdPASS)
        return ESP_OK;
    vQueueDelete(inputs);
    inputs = NULL;
    return ESP_ERR_NO_MEM;
}
