# Home Assistant imports
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT

# General constants for the LEDController integration
DOMAIN = "led_controller"
DEFAULT_NAME = "LEDController"
MANUFACTURER = "LEDController"
PLATFORMS = ["light"]

# API endpoints for the LEDController device
API_CONFIG = "/api/config"
API_CHANNELS = "/api/channels"
API_REBOOT = "/api/device/reboot"
DEFAULT_PORT = 80

# Setup process refresh parameters
INITIAL_REFRESH_ATTEMPTS = 5
INITIAL_REFRESH_DELAY_SECONDS = 2

# Device specific constants
MAX_DUTY = 1024
