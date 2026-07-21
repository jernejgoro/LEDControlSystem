import asyncio
import json
import logging
import aiohttp
import async_timeout
import voluptuous as vol

# Home Assistant imports
from homeassistant import config_entries
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

# Constants for the LEDController integration
from .const import *

# Logger for the LEDController integration
_LOGGER = logging.getLogger(__name__)

# SETUP FORM: basic device connection details
STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
        vol.Required(CONF_HOST): str,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): vol.Coerce(int),
    }
)

# SETUP FORM: configure device: yes / no
CHANNEL_ACTION_SCHEMA = vol.Schema(
    {
        vol.Required("action", default="skip"): vol.In(
            {
                "configure": "YES, configure device outputs.",
                "skip": "NO, keep the current configuration.",
            }
        )
    }
)


# Home Assistant config flow for connecting to the LEDController
class LEDControllerFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    def __init__(self) -> None:
        self._user_data: dict[str, object] = {}

    # STEP 1: Device connection details
    async def async_step_user(self, user_input=None):
        errors: dict[str, str] = {}

        if user_input is not None:
            host = str(user_input.get(CONF_HOST, "")).strip()
            if not host:
                errors["base"] = "invalid_config"
            else:
                port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
                name = (
                    str(user_input.get(CONF_NAME, DEFAULT_NAME)).strip() or DEFAULT_NAME
                )

                # Avoid creating duplicate entries for the same device
                for entry in self._async_current_entries():
                    if (
                        entry.data.get(CONF_HOST) == host
                        and entry.data.get(CONF_PORT, DEFAULT_PORT) == port
                    ):
                        return self.async_abort(reason="already_configured")

                # Save the validated device connection details before moving to the next step
                self._user_data = {
                    CONF_HOST: host,
                    CONF_PORT: port,
                    CONF_NAME: name,
                }
                return await self.async_step_channel_config()

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    # STEP 2: Device channel configuration - ask user if they want to keep the current layout or change it
    async def async_step_channel_config(self, user_input=None):
        if user_input is not None:
            option = user_input.get("action")
            if option == "configure":
                return await self.async_step_channel_config_form()
            if option == "skip":
                return self._create_entry_from_channel_config()

        return self.async_show_form(
            step_id="channel_config",
            data_schema=CHANNEL_ACTION_SCHEMA,
        )

    # STEP 2.1: Device channel configuration form - set the number of RGB and WHITE outputs
    async def async_step_channel_config_form(self, user_input=None):
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                await self._async_configure_channel_counts(user_input)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                _LOGGER.debug(
                    "Channel configuration failed for %s: %s",
                    self._user_data.get(CONF_HOST),
                    exc,
                )
                errors["base"] = "cannot_connect"
            except ValueError as exc:
                _LOGGER.debug("Channel configuration payload rejected: %s", exc)
                errors["base"] = "channel_config_error"
            else:
                return self._create_entry_from_channel_config(user_input)

        # Read the current device config so the form can show sensible defaults.
        current_config = await self._async_get_current_config()
        schema = self._build_channel_schema(current_config)

        return self.async_show_form(
            step_id="channel_config_form",
            data_schema=schema,
            errors=errors,
        )

    # STEP 2.2: Configure the channel counts and apply them to the device
    async def _async_configure_channel_counts(
        self,
        user_input: dict[str, object],
    ) -> None:
        url = self._build_device_url(API_CONFIG)
        payload = {
            "rgb_outputs": int(user_input.get("rgb_outputs", 0)),
            "w_outputs": int(user_input.get("w_outputs", 0)),
        }

        session = async_get_clientsession(self.hass)
        async with async_timeout.timeout(10):
            async with session.put(url, json=payload) as response:
                response_text = (await response.text()).strip()
                if response.status >= 400:
                    response.raise_for_status()

                if response_text.startswith("ERROR"):
                    raise ValueError("Device rejected the channel configuration")
                if not response_text.startswith("Update successful"):
                    raise ValueError("Unexpected response from device")

        await self._async_reboot_device()

    # STEP 3: Create the config entry with the configuration data
    def _create_entry_from_channel_config(
        self,
        user_input: dict[str, object] | None = None,
    ):
        data = dict(self._user_data)
        if user_input is not None:
            data["rgb_outputs"] = int(user_input.get("rgb_outputs", 0))
            data["w_outputs"] = int(user_input.get("w_outputs", 0))
        return self.async_create_entry(
            title=str(self._user_data.get(CONF_NAME, DEFAULT_NAME)),
            data=data,
        )

    # STEP 4: Finalize the config flow and create the entry
    def _build_channel_schema(self, current_config: dict[str, object] | None = None):
        # Use the current device config as the defaults for the form
        default_rgb = 0
        default_w = 0
        if isinstance(current_config, dict):
            default_rgb = int(current_config.get("rgb_outputs", 0))
            default_w = int(current_config.get("w_outputs", 0))

        return vol.Schema(
            {
                vol.Optional(
                    "rgb_outputs", default=default_rgb
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=2, step=1, mode=selector.NumberSelectorMode.SLIDER
                    )
                ),
                vol.Optional("w_outputs", default=default_w): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=6, step=1, mode=selector.NumberSelectorMode.SLIDER
                    )
                ),
            }
        )

    # HELPER: Build the device URL for API requests based on the user-provided host and port
    def _build_device_url(self, path: str) -> str:
        host = str(self._user_data.get(CONF_HOST, "")).strip()
        port = int(self._user_data.get(CONF_PORT, DEFAULT_PORT))
        return f"http://{host}:{port}{path}"

    # HELPER: Fetch the current device configuration from the controller
    async def _async_get_current_config(self) -> dict[str, object] | None:
        url = self._build_device_url(API_CONFIG)

        try:
            session = async_get_clientsession(self.hass)
            async with async_timeout.timeout(10):
                async with session.get(url) as response:
                    response.raise_for_status()
                    text = await response.text()
                    try:
                        data = json.loads(text)
                    except ValueError:
                        return None
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
            _LOGGER.debug(
                "Unable to read current channel config from %s: %s",
                self._user_data.get(CONF_HOST),
                exc,
            )
            return None

        if isinstance(data, dict):
            return data
        return None

    # HELPER: Reboot the device to apply the new channel configuration
    async def _async_reboot_device(self) -> None:
        url = self._build_device_url(API_REBOOT)

        session = async_get_clientsession(self.hass)
        async with async_timeout.timeout(10):
            async with session.post(url, json={}) as response:
                if response.status >= 400:
                    response.raise_for_status()
