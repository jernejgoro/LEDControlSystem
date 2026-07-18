#ifndef LEDC_HTTP_HANDLERS_H
#define LEDC_HTTP_HANDLERS_H
/***************************************************************************************************************/
/*** INCLUDED LIBRARIES ****************************************************************************************/
#include <esp_http_server.h>

/***************************************************************************************************************/
/*** VARIABLES *************************************************************************************************/

/*** HTTP SERVER HANDLES ***/
extern httpd_handle_t http_server_handle;

/*** HTTP SERVER STRUCTURES FOR URI HANDLERS ***/
// OPTIONS handlers for CORS
extern httpd_uri_t options_api;
// GET handlers
extern httpd_uri_t get_channels;
extern httpd_uri_t get_config;
// PUT handlers
extern httpd_uri_t put_channels;
extern httpd_uri_t put_config;
extern httpd_uri_t put_wifi_credentials;
// POST handlers
extern httpd_uri_t post_device_reboot;
// WEB handlers
extern httpd_uri_t get_web;

/***************************************************************************************************************/
/*** FUNCTION DECLARATIONS *************************************************************************************/

/*** HTTP SERVER ***/
// OPTIONS handlers (for HTTP_OPTIONS header to allow CORS)
esp_err_t http_options_handler(httpd_req_t *req);
// API handlers
esp_err_t http_put_api_ch_handler(httpd_req_t *req);
esp_err_t http_put_api_conf_handler(httpd_req_t *req);
esp_err_t http_put_api_cred_handler(httpd_req_t *req);
esp_err_t http_post_api_reboot_handler(httpd_req_t *req);
esp_err_t http_get_api_ch_handler(httpd_req_t *req);
esp_err_t http_get_api_conf_handler(httpd_req_t *req);
// WEB handlers
esp_err_t http_get_web_handler(httpd_req_t *req);

/***************************************************************************************************************/
#endif // LEDC_HTTP_HANDLERS_H