#include "session.h"

#include <stdatomic.h>
#include "agora_auth.h"
#include "app_state.h"
#include "esp_log.h"
#include "esp_attr.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gigbuddy_client.h"
#include "network.h"
#include "settings.h"
#include "webrtc.h"

#define TAG "GB_SESSION"
static atomic_bool requested;
static TaskHandle_t session_thread;
static bool rtc_started, stop_due;
static int64_t last_stop_attempt;

bool session_requested(void)
{
    return atomic_load(&requested);
}

void session_request(bool start)
{
    if (!session_thread) {
        app_set_status(APP_ERROR, "Session task unavailable");
        return;
    }
    if (start) {
        const char *error = gb_voice_config_error();
        if (error) {
            app_set_status(APP_NEEDS_CONFIG, error);
            return;
        }
    }
    app_set_status(start ? APP_STARTING : APP_STOPPING,
                   start ? "Starting GigBuddy" : "Stopping GigBuddy");
    atomic_store(&requested, start);
}

static void close_rtc(void)
{
    if (rtc_started) {
        stop_webrtc();
        rtc_started = false;
        app_set_channel("");
    }
}

static const char *start_voice(void)
{
    if (stop_due && gb_session_stop() != ESP_OK) return "Previous session stop unconfirmed. Retry.";
    gb_session_t session = {0};
    esp_err_t err = gb_session_start(&session, &stop_due);
    last_stop_attempt = 0;
    if (err == ESP_ERR_NOT_ALLOWED) return "Device key rejected by GigBuddy.";
    if (err == ESP_ERR_INVALID_STATE) return "Agora project mismatch. Check the App ID.";
    if (err == ESP_ERR_INVALID_RESPONSE) return "Invalid GigBuddy session response.";
    if (err != ESP_OK) return "Session start failed. Check server and Agora settings.";
    if (!session_requested()) return NULL;

    /* esp_webrtc retains the signaling URL and credential pointers after start. */
    static EXT_RAM_BSS_ATTR char url[AGORA_DEMO_URL_SIZE], token[AGORA_DEMO_TOKEN_SIZE];
    if (agora_auth_create_session(session.app_id, session.channel, session.uid,
                                  url, sizeof(url), token, sizeof(token)) != 0)
        return "Could not sign the Agora WHIP credential.";
    app_set_status(APP_CONNECTING, "Connecting audio");
    if (start_webrtc(url, token) != 0) return "Agora audio connection failed.";
    rtc_started = true;
    app_set_channel(session.channel);
    ESP_LOGI(TAG, "Joining channel=%s uid=%s agent_uid=%s agent_id=%s",
             session.channel, session.uid, session.agent_uid, session.agent_id);
    return NULL;
}

static void session_task(void *argument)
{
    (void)argument;
    for (;;) {
        const char *error = NULL;
        if (session_requested()) {
            if (!network_is_connected()) error = "Wi-Fi disconnected.";
            else if (!network_time_ready()) app_set_status(APP_STARTING, "Waiting for network time");
            else if (!rtc_started) error = start_voice();
            else if (webrtc_needs_restart()) error = "Agora audio disconnected.";
            else query_webrtc();
        }
        if (error && atomic_exchange(&requested, false)) app_set_status(APP_ERROR, error);
        if (!session_requested()) {
            close_rtc();
            int64_t now = esp_timer_get_time();
            bool was_pending = stop_due;
            if (stop_due && network_is_connected() &&
                (!last_stop_attempt || now - last_stop_attempt >= 5000000)) {
                last_stop_attempt = now;
                stop_due = gb_session_stop() != ESP_OK;
            }
            app_snapshot_t state;
            app_get_snapshot(&state);
            if (state.phase == APP_STOPPING || state.phase == APP_RUNNING || state.phase == APP_CONNECTING ||
                (state.phase == APP_IDLE && was_pending && !stop_due))
                app_set_status(APP_IDLE, stop_due ? "Audio stopped. Server stop pending." : "GigBuddy stopped");
        }
        vTaskDelay(pdMS_TO_TICKS(200));
    }
}

esp_err_t session_init(void)
{
    const char *error = gb_voice_config_error();
    app_set_status(error ? APP_NEEDS_CONFIG : APP_IDLE, error ? error : "Press AI to start a visit");
    return xTaskCreate(session_task, "gb_session", 16 * 1024, NULL, 5, &session_thread) == pdPASS
           ? ESP_OK : ESP_ERR_NO_MEM;
}
