#include "gigbuddy_client.h"

#include <ctype.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "esp_crt_bundle.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "settings.h"

#define TAG "GIGBUDDY_API"
#define RESPONSE_LIMIT 8192

typedef struct {
    char *data;
    size_t used;
    bool invalid;
} response_t;

static bool path_id(const char *s)
{
    if (!s || !*s) return false;
    for (; *s; ++s) {
        if (!isalnum((unsigned char)*s) && *s != '_' && *s != '-') return false;
    }
    return true;
}

static bool hex32(const char *s)
{
    return strlen(s) == 32 && strspn(s, "0123456789abcdefABCDEF") == 32;
}

bool gb_api_configured(void)
{
    const char *base = CONFIG_GIGBUDDY_API_BASE;
    const char *key = CONFIG_GIGBUDDY_DEVICE_KEY;
    return strncmp(base, "https://", 8) == 0 && base[8] && base[8] != '/' &&
           !strpbrk(base, "?#@ \t\r\n") && path_id(CONFIG_GIGBUDDY_DEVICE_ID) &&
           key[0] && !strpbrk(key, "\r\n");
}

const char *gb_voice_config_error(void)
{
    if (!gb_api_configured()) return "Configure GigBuddy HTTPS URL, device ID and key.";
    if (!hex32(AGORA_DEMO_APP_ID) || !hex32(AGORA_DEMO_APP_CERT))
        return "Configure the matching Agora App ID and Certificate.";
    if (strncmp(AGORA_DEMO_WHIP_BASE_URL, "https://", 8) != 0)
        return "Configure the Agora HTTPS WHIP URL.";
    return NULL;
}

static esp_err_t receive_body(esp_http_client_event_t *event)
{
    response_t *r = event->user_data;
    if (event->event_id == HTTP_EVENT_ON_DATA && r && r->data && event->data_len > 0) {
        size_t n = (size_t)event->data_len;
        if (n > RESPONSE_LIMIT - r->used || memchr(event->data, 0, n)) {
            r->invalid = true;
            return ESP_FAIL;
        }
        memcpy(r->data + r->used, event->data, n);
        r->used += n;
        r->data[r->used] = 0;
    }
    return ESP_OK;
}

/* Returns transport status separately: 204 screens and 409 signatures carry meaning. */
static esp_err_t request_raw(esp_http_client_method_t method, const char *path, const char *body,
                             int body_len, const char *content_type, char **reply, int *status)
{
    *status = 0;
    if (!gb_api_configured()) return ESP_ERR_INVALID_STATE;
    const char *base = CONFIG_GIGBUDDY_API_BASE;
    size_t n = strlen(base);
    while (n && base[n - 1] == '/') --n;
    char url[512];
    int len = snprintf(url, sizeof(url), "%.*s/device/%s%s", (int)n, base,
                       CONFIG_GIGBUDDY_DEVICE_ID, path);
    if (len < 0 || (size_t)len >= sizeof(url)) return ESP_ERR_INVALID_SIZE;
    response_t response = {0};
    if (reply && !(response.data = calloc(1, RESPONSE_LIMIT + 1))) return ESP_ERR_NO_MEM;
    esp_http_client_config_t config = {
        .url = url, .method = method, .crt_bundle_attach = esp_crt_bundle_attach,
        .disable_auto_redirect = true, .max_authorization_retries = -1,
        .timeout_ms = strcmp(path, "/session/start") == 0 || strcmp(path, "/session/stop") == 0
                      ? 50000 : strcmp(content_type, "image/jpeg") == 0 ? 20000 : 12000,
        .event_handler = receive_body, .user_data = &response,
    };
    /* Only the screen task issues GETs. Reuse its TLS connection across one-second polls. */
    static esp_http_client_handle_t screen_client;
    esp_http_client_handle_t client = method == HTTP_METHOD_GET ? screen_client : NULL;
    esp_err_t err;
    if (client) {
        err = esp_http_client_set_user_data(client, &response);
        if (err == ESP_OK) err = esp_http_client_set_url(client, url);
    } else {
        client = esp_http_client_init(&config);
        err = client ? esp_http_client_set_header(client, "X-Device-Key", CONFIG_GIGBUDDY_DEVICE_KEY)
                     : ESP_ERR_NO_MEM;
    }
    if (err == ESP_OK && body) {
        err = esp_http_client_set_header(client, "Content-Type", content_type);
        if (err == ESP_OK) err = esp_http_client_set_post_field(client, body, body_len);
    }
    if (err == ESP_OK) {
        err = esp_http_client_perform(client);
        *status = esp_http_client_get_status_code(client);
        if (err == ESP_OK && (response.invalid || (*status != 204 && !esp_http_client_is_complete_data_received(client))))
            err = ESP_ERR_INVALID_RESPONSE;
    }
    if (method == HTTP_METHOD_GET && err == ESP_OK && (*status == 200 || *status == 204)) {
        esp_http_client_set_user_data(client, NULL);
        screen_client = client;
    } else if (client) {
        if (client == screen_client) screen_client = NULL;
        esp_http_client_cleanup(client);
    }
    if (err != ESP_OK || *status >= 400)
        ESP_LOGW(TAG, "%s HTTP %d (%s)", path, *status, esp_err_to_name(err));
    if (reply) *reply = response.data;
    return err;
}

static esp_err_t request(esp_http_client_method_t method, const char *path, const char *body,
                         char **reply, int *status)
{
    return request_raw(method, path, body, body ? (int)strlen(body) : 0, "application/json", reply, status);
}

esp_err_t gb_post_photo(const char *ref, const uint8_t *jpeg, size_t len)
{
    if (!path_id(ref) || !jpeg || !len || len > INT_MAX) return ESP_ERR_INVALID_ARG;
    char path[64];
    if (snprintf(path, sizeof(path), "/photo?ref=%s", ref) >= (int)sizeof(path))
        return ESP_ERR_INVALID_SIZE;
    int status;
    char *reply = NULL;
    esp_err_t err = request_raw(HTTP_METHOD_POST, path, (const char *)jpeg, (int)len,
                                "image/jpeg", &reply, &status);
    if (err == ESP_OK && status != 200) {
        cJSON *json = status == 409 ? cJSON_ParseWithOpts(reply, NULL, true) : NULL;
        const char *detail = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(json, "detail"));
        err = detail && !strcmp(detail, "photo already uploaded") ? ESP_OK : ESP_FAIL;
        cJSON_Delete(json);
    }
    free(reply);
    return err;
}

static bool field(const cJSON *json, const char *key, char *out, size_t cap)
{
    const cJSON *v = cJSON_GetObjectItemCaseSensitive(json, key);
    if (!cJSON_IsString(v) || !v->valuestring[0] || strlen(v->valuestring) >= cap) return false;
    for (const unsigned char *p = (const unsigned char *)v->valuestring; *p; ++p)
        if (*p < ' ' || *p == 127) return false;
    strcpy(out, v->valuestring);
    return true;
}

esp_err_t gb_session_start(gb_session_t *session, bool *may_have_started)
{
    *may_have_started = false;
    if (gb_voice_config_error()) return ESP_ERR_INVALID_STATE;
    char *body = NULL;
    int status;
    esp_err_t err = request(HTTP_METHOD_POST, "/session/start", NULL, &body, &status);
    /* A timeout or unusable 200 can still leave a running agent on the server. */
    *may_have_started = status == 200 || (err != ESP_OK && status <= 0);
    if (err == ESP_OK) {
        if (status == 401 || status == 403) err = ESP_ERR_NOT_ALLOWED;
        else if (status != 200) err = ESP_FAIL;
        else {
            cJSON *json = cJSON_ParseWithOpts(body, NULL, true);
            if (!field(json, "app_id", session->app_id, sizeof(session->app_id)) ||
                !field(json, "channel", session->channel, sizeof(session->channel)) ||
                !field(json, "uid", session->uid, sizeof(session->uid)) ||
                !field(json, "agent_uid", session->agent_uid, sizeof(session->agent_uid)) ||
                !field(json, "agent_id", session->agent_id, sizeof(session->agent_id)) ||
                strcmp(session->uid, session->agent_uid) == 0)
                err = ESP_ERR_INVALID_RESPONSE;
            else if (strcmp(session->app_id, AGORA_DEMO_APP_ID) != 0)
                err = ESP_ERR_INVALID_STATE;
            cJSON_Delete(json);
        }
    }
    free(body);
    return err;
}

static esp_err_t post(const char *path, const char *body, int expected)
{
    int status;
    esp_err_t err = request(HTTP_METHOD_POST, path, body, NULL, &status);
    if (err != ESP_OK) return err;
    return status == expected ? ESP_OK : ESP_FAIL;
}

esp_err_t gb_session_stop(void) { return post("/session/stop", NULL, 204); }
esp_err_t gb_post_fall(void) { return post("/fall", NULL, 202); }

esp_err_t gb_get_screen(int since, screen_view_t *view, bool *changed)
{
    char path[48];
    snprintf(path, sizeof(path), "/screen?since=%d", since);
    char *body = NULL;
    int status;
    *changed = false;
    esp_err_t err = request(HTTP_METHOD_GET, path, NULL, &body, &status);
    if (err == ESP_OK && status != 204) {
        if (status == 200 && screen_parse(body, view)) *changed = true;
        else err = ESP_ERR_INVALID_RESPONSE;
    }
    free(body);
    return err;
}

esp_err_t gb_post_action(const char *action, const char *ref)
{
    if (strcmp(action, "fall_ok") != 0 &&
        ((strcmp(action, "approve") != 0 && strcmp(action, "reject") != 0) || !path_id(ref)))
        return ESP_ERR_INVALID_ARG;
    if (*ref && !path_id(ref)) return ESP_ERR_INVALID_ARG;
    char body[96];
    int n = snprintf(body, sizeof(body), "{\"action\":\"%s\",\"ref\":\"%s\"}", action, ref);
    if (n < 0 || (size_t)n >= sizeof(body)) return ESP_ERR_INVALID_SIZE;
    return post("/action", body, 204);
}

esp_err_t gb_post_signature(const char *id, const char *body, char *url, size_t cap)
{
    if (!path_id(id)) return ESP_ERR_INVALID_ARG;
    char path[80];
    int n = snprintf(path, sizeof(path), "/agreement/%s/sign", id);
    if (n < 0 || (size_t)n >= sizeof(path)) return ESP_ERR_INVALID_SIZE;
    int status;
    char *reply = NULL;
    esp_err_t err = request(HTTP_METHOD_POST, path, body, &reply, &status);
    if (err == ESP_OK) {
        cJSON *json = cJSON_ParseWithOpts(reply, NULL, true);
        if ((status != 200 && status != 409) || !field(json, "url", url, cap) ||
            strncmp(url, "https://", 8) != 0)
            err = ESP_ERR_INVALID_RESPONSE;
        cJSON_Delete(json);
    }
    free(reply);
    return err;
}
