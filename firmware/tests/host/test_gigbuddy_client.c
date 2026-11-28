#include <assert.h>
#include <stdio.h>
#include <string.h>

#define CONFIG_GIGBUDDY_API_BASE "https://gb.example/"
#define CONFIG_GIGBUDDY_DEVICE_ID "mosaico-01"
#define CONFIG_GIGBUDDY_DEVICE_KEY "unit-test-device"
#define CONFIG_MYBOT_APP_ID "970ca35de60c44645bbae8a215061b33"
#define CONFIG_MYBOT_APP_CERT "0123456789abcdef0123456789abcdef"
#define CONFIG_MYBOT_WHIP_BASE_URL "https://whip.example"
#include "../../main/gigbuddy_client.c"

struct host_http {
    esp_http_client_config_t config;
    bool device_key, json;
};
static struct host_http http[2];
static const char *route, *payload, *reply;
static int code;
static size_t payload_length;

static void fixture(const char *path, const char *body, int status, const char *response)
{
    route = path;
    payload = body;
    payload_length = body ? strlen(body) : 0;
    code = status;
    reply = response;
}

void host_log(const char *tag, const char *fmt, ...) { (void)tag; (void)fmt; }
const char *esp_err_to_name(esp_err_t err) { (void)err; return "test"; }
void esp_crt_bundle_attach(void) {}

esp_err_t esp_http_client_set_url(esp_http_client_handle_t h, const char *actual)
{
    (void)h;
    char url[256];
    snprintf(url, sizeof(url), "https://gb.example/device/mosaico-01%s", route);
    assert(!strcmp(actual, url));
    return ESP_OK;
}
esp_err_t esp_http_client_set_user_data(esp_http_client_handle_t h, void *data)
{
    h->config.user_data = data;
    return ESP_OK;
}
esp_http_client_handle_t esp_http_client_init(const esp_http_client_config_t *cfg)
{
    assert(cfg->method == (!strncmp(route, "/screen?", 8) ? HTTP_METHOD_GET : HTTP_METHOD_POST));
    assert(cfg->crt_bundle_attach == esp_crt_bundle_attach && cfg->disable_auto_redirect);
    struct host_http *h = &http[cfg->method];
    *h = (struct host_http){ .config = *cfg };
    esp_http_client_set_url(h, cfg->url);
    return h;
}
esp_err_t esp_http_client_set_header(esp_http_client_handle_t h, const char *key, const char *value)
{
    if (!strcmp(key, "X-Device-Key")) h->device_key = !strcmp(value, CONFIG_GIGBUDDY_DEVICE_KEY);
    else {
        assert(!strcmp(key, "Content-Type") && !strcmp(value, !strncmp(route, "/photo?", 7) ? "image/jpeg" : "application/json"));
        h->json = true;
    }
    return ESP_OK;
}
esp_err_t esp_http_client_set_post_field(esp_http_client_handle_t h, const char *body, int len)
{
    assert(h->json && payload && (size_t)len == payload_length && !memcmp(body, payload, payload_length));
    return ESP_OK;
}
esp_err_t esp_http_client_perform(esp_http_client_handle_t h)
{
    assert(h->device_key && h->json == (payload != NULL));
    if (code == 0) return ESP_FAIL;
    for (size_t i = 0, n = strlen(reply); i < n;) {
        int size = n - i > 127 ? 127 : (int)(n - i);
        esp_http_client_event_t event = { .event_id = HTTP_EVENT_ON_DATA, .data = reply + i,
            .data_len = size, .user_data = h->config.user_data };
        h->config.event_handler(&event);
        i += size;
    }
    return ESP_OK;
}
int esp_http_client_get_status_code(esp_http_client_handle_t h) { (void)h; return code; }
bool esp_http_client_is_complete_data_received(esp_http_client_handle_t h) { (void)h; return code != 204; }
void esp_http_client_cleanup(esp_http_client_handle_t h) { assert(h == &http[HTTP_METHOD_GET] || h == &http[HTTP_METHOD_POST]); }

int main(void)
{
    gb_session_t session = {0};
    bool started, changed;
    const char *ids = "\"channel\":\"gb_mosaico-01_77\",\"uid\":\"1001\",\"agent_uid\":\"1000\",\"agent_id\":\"A1\"";
    char response[256];
    snprintf(response, sizeof(response), "{%s,\"app_id\":\"%s\"}", ids, CONFIG_MYBOT_APP_ID);
    fixture("/session/start", NULL, 200, response);
    assert(gb_session_start(&session, &started) == ESP_OK && started);
    assert(!strcmp(session.channel, "gb_mosaico-01_77") && !strcmp(session.uid, "1001"));
    snprintf(response, sizeof(response), "{%s,\"app_id\":\"00000000000000000000000000000000\"}", ids);
    assert(gb_session_start(&session, &started) == ESP_ERR_INVALID_STATE && started);
    fixture("/session/start", NULL, 200, "{}");
    assert(gb_session_start(&session, &started) == ESP_ERR_INVALID_RESPONSE && started);
    fixture("/session/start", NULL, 401, "unauthorized");
    assert(gb_session_start(&session, &started) == ESP_ERR_NOT_ALLOWED && !started);
    fixture("/session/start", NULL, 0, "");
    assert(gb_session_start(&session, &started) != ESP_OK && started);

    screen_view_t view;
    fixture("/screen?since=0", NULL, 200, "{\"version\":8,\"view\":\"approval\",\"data\":{\"id\":\"ap_1\",\"item\":\"Gas\",\"price_rm\":120}}");
    assert(gb_get_screen(0, &view, &changed) == ESP_OK && changed && view.version == 8);
    fixture("/screen?since=8", NULL, 204, "");
    assert(gb_get_screen(8, &view, &changed) == ESP_OK && !changed);
    char huge[8194];
    memset(huge, ' ', sizeof(huge)-1);
    huge[sizeof(huge)-1] = 0;
    fixture("/screen?since=8", NULL, 200, huge);
    assert(gb_get_screen(8, &view, &changed) != ESP_OK && !changed);
    fixture("/action", "{\"action\":\"approve\",\"ref\":\"ap_1\"}", 204, "");
    assert(gb_post_action("approve", "ap_1") == ESP_OK);
    assert(gb_post_action("approve", "../bad") == ESP_ERR_INVALID_ARG);
    const uint8_t jpeg[] = {0xff, 0xd8, 0, 0xff, 0xd9, 0};
    fixture("/photo?ref=ph_1", (const char *)jpeg, 200, "{}");
    payload_length = sizeof(jpeg) - 1;
    assert(gb_post_photo("ph_1", jpeg, payload_length) == ESP_OK);
    code = 409;
    reply = "{\"detail\":\"photo already uploaded\"}";
    assert(gb_post_photo("ph_1", jpeg, payload_length) == ESP_OK);
    reply = "{\"detail\":\"No open job\"}";
    assert(gb_post_photo("ph_1", jpeg, payload_length) != ESP_OK);
    assert(gb_post_photo("ph_1&ref=else", jpeg, payload_length) == ESP_ERR_INVALID_ARG);
    fixture("/fall", NULL, 202, "null");
    assert(gb_post_fall() == ESP_OK);
    fixture("/action", "{\"action\":\"fall_ok\",\"ref\":\"\"}", 204, "");
    assert(gb_post_action("fall_ok", "") == ESP_OK);
    const char *ink = "{\"strokes\":[[[1,2],[3,4]]]}";
    char url[193];
    fixture("/agreement/ag_1/sign", ink, 409, "{\"url\":\"https://gb.example/a/signed.pdf\"}");
    assert(gb_post_signature("ag_1", ink, url, sizeof(url)) == ESP_OK && strstr(url, "signed.pdf"));
    fixture("/agreement/ag_1/sign", ink, 409, "{\"detail\":\"conflict\"}");
    assert(gb_post_signature("ag_1", ink, url, sizeof(url)) != ESP_OK);
    fixture("/session/stop", NULL, 204, "");
    assert(gb_session_stop() == ESP_OK);
    puts("PASS: authenticated session, project match, versioned screens, decisions, signature and fall routes");
    return 0;
}
