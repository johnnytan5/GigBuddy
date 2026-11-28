#pragma once
#include <stdbool.h>
#include "esp_err.h"

typedef enum { HTTP_METHOD_GET, HTTP_METHOD_POST } esp_http_client_method_t;
enum { HTTP_EVENT_ON_DATA };
typedef struct {
    int event_id, data_len;
    void *user_data;
    const void *data;
} esp_http_client_event_t;

typedef struct {
    const char *url;
    esp_http_client_method_t method;
    bool disable_auto_redirect;
    int timeout_ms, max_authorization_retries;
    void (*crt_bundle_attach)(void);
    esp_err_t (*event_handler)(esp_http_client_event_t *);
    void *user_data;
} esp_http_client_config_t;

typedef struct host_http *esp_http_client_handle_t;
esp_http_client_handle_t esp_http_client_init(const esp_http_client_config_t *cfg);
esp_err_t esp_http_client_set_user_data(esp_http_client_handle_t h, void *data);
esp_err_t esp_http_client_set_url(esp_http_client_handle_t h, const char *url);
esp_err_t esp_http_client_set_header(esp_http_client_handle_t h, const char *name, const char *value);
esp_err_t esp_http_client_set_post_field(esp_http_client_handle_t h, const char *body, int len);
esp_err_t esp_http_client_perform(esp_http_client_handle_t h);
int esp_http_client_get_status_code(esp_http_client_handle_t h);
bool esp_http_client_is_complete_data_received(esp_http_client_handle_t h);
void esp_http_client_cleanup(esp_http_client_handle_t h);
