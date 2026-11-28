#include <assert.h>
#include <setjmp.h>
#include <stdio.h>
#include <string.h>
#include "../../main/session.c"

static app_snapshot_t state;
static TaskFunction_t task;
static jmp_buf scheduler;
static int64_t now = 1000000;
static bool online = true, synced = true, cancel_start;
static esp_err_t start_result = ESP_OK, stop_result = ESP_OK;
static unsigned starts, stops, rtc_opens, rtc_closes, queries;
static const char *rtc_url, *config_error;

void host_log(const char *tag, const char *fmt, ...) { (void)tag; (void)fmt; }
bool network_is_connected(void) { return online; }
bool network_time_ready(void) { return synced; }
int64_t esp_timer_get_time(void) { return now; }
const char *gb_voice_config_error(void) { return config_error; }
void app_get_snapshot(app_snapshot_t *s) { *s = state; }
void app_set_status(app_phase_t phase, const char *message)
{
    state.phase = phase;
    snprintf(state.message, sizeof(state.message), "%s", message);
}
void app_set_channel(const char *ch) { snprintf(state.channel, sizeof(state.channel), "%s", ch); }
BaseType_t xTaskCreate(TaskFunction_t fn, const char *name, uint32_t stack, void *arg,
                       UBaseType_t prio, TaskHandle_t *handle)
{
    (void)name; (void)stack; (void)arg; (void)prio;
    task = fn;
    *handle = &state;
    return pdPASS;
}
void vTaskDelay(TickType_t ticks) { assert(ticks); longjmp(scheduler, 1); }
static void tick(void)
{
    now += 200000;
    if (!setjmp(scheduler)) task(NULL);
}
esp_err_t gb_session_start(gb_session_t *s, bool *may_have_started)
{
    starts++;
    *may_have_started = start_result != ESP_ERR_NOT_ALLOWED;
    *s = (gb_session_t){.app_id="app", .channel="assigned", .uid="1001", .agent_uid="1000", .agent_id="A"};
    if (cancel_start) session_request(false);
    return start_result;
}
esp_err_t gb_session_stop(void) { ++stops; return stop_result; }
int agora_auth_create_session(const char *app, const char *channel, const char *uid,
                              char *url, size_t n, char *token, size_t m)
{
    assert(!strcmp(app, "app") && !strcmp(channel, "assigned") && !strcmp(uid, "1001"));
    snprintf(url, n, "https://whip/assigned");
    snprintf(token, m, "test-jwt");
    return 0;
}
int start_webrtc(const char *url, const char *token)
{
    ++rtc_opens;
    rtc_url = url;
    assert(!strcmp(token, "test-jwt"));
    app_set_status(APP_RUNNING, "Running");
    return 0;
}
int stop_webrtc(void) { ++rtc_closes; return 0; }
bool webrtc_needs_restart(void) { return false; }
void query_webrtc(void) { ++queries; assert(!strcmp(rtc_url, "https://whip/assigned")); }

int main(void)
{
    assert(session_init() == ESP_OK);
    tick();
    assert(!starts && state.phase == APP_IDLE);
    config_error = "Configure GigBuddy HTTPS URL, device ID and key.";
    session_request(true);
    tick();
    assert(!starts && !session_requested() && state.phase == APP_NEEDS_CONFIG);
    config_error = NULL;
    synced = false;
    session_request(true);
    tick();
    assert(!starts && session_requested());
    synced = true;
    tick(); tick();
    assert(starts == 1 && rtc_opens == 1 && queries == 1 && !strcmp(state.channel, "assigned"));
    online = false;
    tick();
    assert(!session_requested() && rtc_closes == 1 && !stops && state.phase == APP_ERROR);
    online = true;
    stop_result = ESP_FAIL;
    tick(); tick();
    assert(stops == 1);
    now += 5000000;
    stop_result = ESP_OK;
    tick();
    assert(stops == 2);
    cancel_start = true;
    session_request(true);
    tick();
    assert(starts == 2 && !session_requested() && rtc_opens == 1 && stops == 3);
    cancel_start = false;
    start_result = ESP_ERR_INVALID_STATE;
    session_request(true);
    tick();
    assert(state.phase == APP_ERROR && strstr(state.message, "App ID") && rtc_opens == 1 && stops == 4);
    start_result = ESP_ERR_NOT_ALLOWED;
    session_request(true);
    tick();
    assert(state.phase == APP_ERROR && strstr(state.message, "key") && stops == 4);
    puts("PASS: button-driven sessions, clock sync, assigned RTC identity, cancel and remote cleanup");
}
