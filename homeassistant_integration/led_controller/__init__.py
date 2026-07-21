import asyncio
import json
import logging
import aiohttp
import async_timeout
from datetime import timedelta
from urllib.parse import urlparse

# Home Assistant imports
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

# Constants for the LEDController integration
from .const import *

# Logger for the LEDController integration
_LOGGER = logging.getLogger(__name__)


# Coordinates reads and writes for the LEDController device
class HAIntegrationCoordinator(DataUpdateCoordinator[dict[str, dict[str, int]]]):
    def __init__(
        self,
        hass: HomeAssistant,
        session: aiohttp.ClientSession,
        host: str,
        port: int,
        scheme: str,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="LEDController",
            # Update interval for periodic refreshes of device state
            update_interval=timedelta(minutes=1),
        )
        self.session = session
        self.host = host
        self.port = port
        self.scheme = scheme

    # HELPER: Build a full URL for the device API endpoints
    def _build_url(self, path: str) -> str:
        return f"{self.scheme}://{self.host}:{self.port}{path}"

    # HELPER: Fetch JSON data from the device API endpoints
    async def _fetch_json(self, path: str) -> dict[str, int]:
        async with async_timeout.timeout(5):
            async with self.session.get(self._build_url(path)) as response:
                response.raise_for_status()
                text = await response.text()
                try:
                    return json.loads(text)
                except ValueError as exc:
                    # Log the invalid JSON and raise an exception to indicate the failure
                    _LOGGER.debug("Invalid JSON from %s endpoint: %s", path, text)
                    raise ValueError(
                        f"Invalid JSON response from {path} endpoint"
                    ) from exc

    # HELPER: Fetch the current device configuration and channel states from the device
    async def _async_update_data(self) -> dict[str, dict[str, int]]:
        try:
            config = await self._fetch_json(API_CONFIG)
            channels = await self._fetch_json(API_CHANNELS)
        except (asyncio.TimeoutError, aiohttp.ClientError, ValueError) as exc:
            raise UpdateFailed(f"Error communicating with device: {exc}") from exc

        if not isinstance(config, dict) or not isinstance(channels, dict):
            raise UpdateFailed("Invalid response from device")

        return {"config": config, "channels": channels}

    # HELPER: Send channel updates to the device
    async def async_put_channels(self, payload: dict[str, int]) -> None:
        try:
            async with async_timeout.timeout(5):
                async with self.session.put(
                    self._build_url(API_CHANNELS), json=payload
                ) as response:
                    response.raise_for_status()
        except (asyncio.TimeoutError, aiohttp.ClientError, ValueError) as exc:
            raise UpdateFailed(f"Error sending command to device: {exc}") from exc


# HELPER: Normalize the host and port values, accepting either a plain host or a full URL
def _normalize_host_port(host: str, port: int) -> tuple[str, int, str]:
    parsed = urlparse(host)
    scheme = parsed.scheme or "http"
    if parsed.scheme:
        host = parsed.hostname or host
        if parsed.port:
            port = parsed.port
    return host.rstrip("/"), port, scheme


# HELPER: Set up the integration entry, creating the coordinator and forwarding the light platform
async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    # Create a session for HTTP requests to the device
    session = async_get_clientsession(hass)
    host = entry.data[CONF_HOST]
    port = entry.data.get(CONF_PORT, DEFAULT_PORT)
    host, port, scheme = _normalize_host_port(host, port)

    _LOGGER.debug(
        "Setting up HA Integration with host=%s port=%s scheme=%s", host, port, scheme
    )

    # Create the coordinator to manage device state and communication
    coordinator = HAIntegrationCoordinator(hass, session, host, port, scheme)
    refresh_failed = False

    # Attempt to refresh the device state multiple times to ensure we have valid data
    for attempt in range(INITIAL_REFRESH_ATTEMPTS):
        try:
            # Await the first refresh to populate the coordinator with device data
            await coordinator.async_config_entry_first_refresh()
            if coordinator.data.get("config") and coordinator.data.get("channels"):
                break
        except Exception as exc:
            # Log the failure and mark that the refresh failed
            refresh_failed = True
            _LOGGER.debug(
                "Initial refresh attempt %s failed for %s: %s", attempt + 1, host, exc
            )

        if attempt < INITIAL_REFRESH_ATTEMPTS - 1:
            # Wait before retrying to give the device time to respond
            await asyncio.sleep(INITIAL_REFRESH_DELAY_SECONDS)
    else:
        if refresh_failed:
            # Log a warning if the initial refresh failed after multiple attempts
            _LOGGER.warning(
                "Device did not respond after %s attempts, continuing with empty state",
                INITIAL_REFRESH_ATTEMPTS,
            )
        else:
            # Log a warning if the device did not return valid config and channel data
            _LOGGER.warning(
                "Device did not return config and channel data after reboot, continuing with empty state"
            )
        # Set the coordinator data to empty dictionaries to allow the integration to continue
        coordinator.async_set_updated_data({"config": {}, "channels": {}})

    # Store the coordinator in hass.data for access by the light platform
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    # Forward the entry setup to the light platform, which will create the light entities
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


# HELPER: Unload the integration entry, removing the coordinator and unloading the light platform
async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
