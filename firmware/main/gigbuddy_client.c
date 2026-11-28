#include "gigbuddy_client.h"

#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cJSON.h"
#include "esp_crt_bundle.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "sdkconfig.h"

#define TAG "GIGBUDDY"
#define RESPONSE_LIMIT 8192

typedef struct {
    char *body;
    size_t used;
    esp_err_t error;
} response_t;

static atomic_bool session_open;

static esp_err_t on_event(esp_http_client_event_t *event)
{
    response_t *r = event->user_data;
    if (event->event_id == HTTP_EVENT_ON_DATA && event->data_len > 0) {
        if ((size_t)event->data_len > RESPONSE_LIMIT - r->used) {
            r->error = ESP_ERR_NO_MEM;
            return ESP_ERR_NO_MEM;
        }
        memcpy(r->body + r->used, event->data, event->data_len);
        r->used += event->data_len;
        r->body[r->used] = '\0';
    }
    return ESP_OK;
}

/* On success *body is a heap string the caller frees. */
static esp_err_t request_raw(esp_http_client_method_t method, const char *path, const char *data, size_t data_len,
                             const char *content_type, char **body, int *status, int timeout_ms)
{
    char url[256];
    if (snprintf(url, sizeof(url), "%s/device/%s%s", CONFIG_GIGBUDDY_API_BASE,
                 CONFIG_GIGBUDDY_DEVICE_ID, path) >= (int)sizeof(url)) {
        return ESP_ERR_INVALID_SIZE;
    }
    response_t r = {.body = calloc(1, RESPONSE_LIMIT + 1)};
    if (!r.body) {
        return ESP_ERR_NO_MEM;
    }
    esp_http_client_config_t config = {
        .url = url, .method = method, .timeout_ms = timeout_ms,
        .crt_bundle_attach = esp_crt_bundle_attach,
        .event_handler = on_event, .user_data = &r,
        .buffer_size = 1024, .buffer_size_tx = 1536,
    };
    esp_http_client_handle_t client = esp_http_client_init(&config);
    esp_err_t result = client ? esp_http_client_set_header(client, "X-Device-Key", CONFIG_GIGBUDDY_DEVICE_KEY)
                              : ESP_ERR_NO_MEM;
    if (result == ESP_OK && data) {
        esp_http_client_set_header(client, "Content-Type", content_type);
        result = esp_http_client_set_post_field(client, data, (int)data_len);
    }
    if (result == ESP_OK) {
        result = esp_http_client_perform(client);
    }
    if (result == ESP_OK && r.error != ESP_OK) {
        result = r.error;
    }
    *status = client ? esp_http_client_get_status_code(client) : 0;
    if (client) {
        esp_http_client_cleanup(client);
    }
    if (result != ESP_OK) {
        ESP_LOGW(TAG, "%s failed: %s", path, esp_err_to_name(result));
        free(r.body);
        return result;
    }
    *body = r.body;
    return ESP_OK;
}

static esp_err_t request(esp_http_client_method_t method, const char *path, const char *json,
                         char **body, int *status, int timeout_ms)
{
    return request_raw(method, path, json, json ? strlen(json) : 0, "application/json", body, status, timeout_ms);
}

static esp_err_t simple(esp_http_client_method_t method, const char *path, const char *json, int ok_status)
{
    char *body = NULL;
    int status = 0;
    esp_err_t result = request(method, path, json, &body, &status, 12000);
    free(body);
    if (result == ESP_OK && status != ok_status) {
        ESP_LOGW(TAG, "%s HTTP %d", path, status);
        return ESP_FAIL;
    }
    return result;
}

static bool copy_field(const cJSON *root, const char *key, char *out, size_t cap)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(root, key);
    if (!cJSON_IsString(item) || strlen(item->valuestring) >= cap) {
        return false;
    }
    memcpy(out, item->valuestring, strlen(item->valuestring) + 1);
    return true;
}

esp_err_t gb_session_start(bot_station_conversation_t *out)
{
    char *body = NULL;
    int status = 0;
    /* ConvoAI join can take several seconds */
    esp_err_t result = request(HTTP_METHOD_POST, "/session/start", NULL, &body, &status, 20000);
    if (result != ESP_OK) {
        return result;
    }
    if (status != 200) {
        ESP_LOGE(TAG, "session/start HTTP %d: %.200s", status, body);
        free(body);
        return ESP_FAIL;
    }
    memset(out, 0, sizeof(*out));
    cJSON *root = cJSON_Parse(body);
    bool ok = root && copy_field(root, "app_id", out->app_id, sizeof(out->app_id)) &&
              copy_field(root, "channel", out->channel, sizeof(out->channel)) &&
              copy_field(root, "uid", out->uid, sizeof(out->uid)) &&
              copy_field(root, "agent_uid", out->agent_uid, sizeof(out->agent_uid)) &&
              copy_field(root, "agent_id", out->agent_id, sizeof(out->agent_id));
    cJSON_Delete(root);
    free(body);
    if (!ok) {
        return ESP_ERR_INVALID_RESPONSE;
    }
    snprintf(out->conversation_id, sizeof(out->conversation_id), "%s", out->agent_id);
    atomic_store(&session_open, true);
    ESP_LOGI(TAG, "Session started: channel=%s agent=%s", out->channel, out->agent_id);
    return ESP_OK;
}

esp_err_t gb_session_stop(void)
{
    atomic_store(&session_open, false);
    return simple(HTTP_METHOD_POST, "/session/stop", NULL, 204);
}

bool gb_has_session(void)
{
    return atomic_load(&session_open);
}

esp_err_t gb_get_screen(int since, char *json, size_t cap, int *http_status)
{
    char path[48];
    snprintf(path, sizeof(path), "/screen?since=%d", since);
    char *body = NULL;
    esp_err_t result = request(HTTP_METHOD_GET, path, NULL, &body, http_status, 5000);
    if (result == ESP_OK) {
        snprintf(json, cap, "%s", body);
        free(body);
    }
    return result;
}

esp_err_t gb_post_action(const char *action, const char *ref)
{
    cJSON *root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "action", action);
    cJSON_AddStringToObject(root, "ref", ref ? ref : "");
    char *json = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    esp_err_t result = json ? simple(HTTP_METHOD_POST, "/action", json, 204) : ESP_ERR_NO_MEM;
    cJSON_free(json);
    return result;
}

esp_err_t gb_post_sign(const char *agreement_id, const char *strokes_json, char *url, size_t cap)
{
    char path[64];
    snprintf(path, sizeof(path), "/agreement/%s/sign", agreement_id);
    size_t size = strlen(strokes_json) + 16;
    char *json = malloc(size);
    if (!json) {
        return ESP_ERR_NO_MEM;
    }
    snprintf(json, size, "{\"strokes\":%s}", strokes_json);
    char *body = NULL;
    int status = 0;
    esp_err_t result = request(HTTP_METHOD_POST, path, json, &body, &status, 15000);
    free(json);
    if (result != ESP_OK) {
        return result;
    }
    cJSON *root = cJSON_Parse(body);
    bool ok = (status == 200 || status == 409) && root && copy_field(root, "url", url, cap);
    cJSON_Delete(root);
    free(body);
    return ok ? ESP_OK : ESP_FAIL;
}

esp_err_t gb_post_fall(void)
{
    return simple(HTTP_METHOD_POST, "/fall", NULL, 202);
}

esp_err_t gb_post_photo(const char *ref, const uint8_t *jpeg, size_t len)
{
    char path[48];
    snprintf(path, sizeof(path), ref && *ref ? "/photo?ref=%s" : "/photo", ref ? ref : "");
    char *body = NULL;
    int status = 0;
    esp_err_t result = request_raw(HTTP_METHOD_POST, path, (const char *)jpeg, len, "image/jpeg", &body, &status, 20000);
    free(body);
    if (result == ESP_OK && status != 200) {
        ESP_LOGW(TAG, "photo upload HTTP %d", status);
        return ESP_FAIL;
    }
    return result;
}
