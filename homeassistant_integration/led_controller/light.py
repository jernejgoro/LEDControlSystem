# Home Assistant imports
from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import color as color_util

# Coordinator for the LEDController integration
from . import HAIntegrationCoordinator

# Constants for the LEDController integration
from .const import *


# HELPER: Convert the duty value from LEDController (0 - MAX_DUTY) to Home Assistant brightness (0-255)
def duty_to_brightness(value: int) -> int:
    # Clamp the value so invalid input cannot break the conversion
    return min(255, max(0, round(value * 255 / MAX_DUTY)))


# HELPER: Convert Home Assistant brightness (0-255) to the duty value for LEDController (0 - MAX_DUTY)
def brightness_to_duty(value: int) -> int:
    # Convert back to the device's native duty scale.
    return min(MAX_DUTY, max(0, round(value * MAX_DUTY / 255)))


# Shared base class for both RGB and WHITE light entities, providing common properties and methods.
class BaseLEDLightEntity(CoordinatorEntity, LightEntity):
    def __init__(
        self, coordinator: HAIntegrationCoordinator, name: str, unique_id: str
    ) -> None:
        super().__init__(coordinator)
        self._name = name
        self._unique_id = unique_id

    @property
    def _channels(self) -> dict[str, int]:
        return self.coordinator.data["channels"]

    @property
    def name(self) -> str:
        return self._name

    @property
    def unique_id(self) -> str:
        return self._unique_id

    @property
    def device_info(self) -> DeviceInfo:
        return {
            "identifiers": {(DOMAIN, self._unique_id)},
            "name": self._name,
            "manufacturer": MANUFACTURER,
        }


# RGB light entity class that supports color and brightness control through three device channels
class RGBLightEntity(BaseLEDLightEntity):
    # RGB entities use HS color control
    _attr_color_mode = ColorMode.HS
    _attr_supported_color_modes = {ColorMode.HS}

    def __init__(
        self,
        coordinator: HAIntegrationCoordinator,
        name: str,
        unique_id: str,
        channel_offset: int,
    ) -> None:
        super().__init__(coordinator, name, unique_id)
        self._channel_offset = channel_offset

    # HELPER: Apply the payload to the device and refresh the coordinator data
    async def _async_apply_payload(self, payload: dict[str, int]) -> None:
        await self.coordinator.async_put_channels(payload)
        await self.coordinator.async_request_refresh()

    @property
    def is_on(self) -> bool:
        # All three RGB channels need to be enabled for the entity to appear on
        return all(
            int(self._channels.get(f"ch{self._channel_offset + i}_enable", 0)) == 1
            for i in range(3)
        )

    @property
    def brightness(self) -> int | None:
        # The brightness is determined by the maximum duty value among the three RGB channels
        values = [
            int(self._channels.get(f"ch{self._channel_offset + i}_duty", 0))
            for i in range(3)
        ]
        return duty_to_brightness(max(values))

    @property
    def hs_color(self) -> tuple[float, float] | None:
        # Convert the RGB duty values to Home Assistant HS color format
        rgb = [
            int(self._channels.get(f"ch{self._channel_offset + i}_duty", 0))
            for i in range(3)
        ]
        rgb_255 = [round(value * 255 / MAX_DUTY) for value in rgb]
        return color_util.color_RGB_to_hs(*rgb_255)

    # HELPER: Turn on the RGB light, applying color and brightness settings
    async def async_turn_on(self, **kwargs) -> None:
        # Build the payload to send to the device based on the provided color and brightness parameters
        payload: dict[str, int] = {}

        if kwargs.get("hs_color") is not None:
            hue, sat = kwargs["hs_color"]
        else:
            current_hs = self.hs_color
            if current_hs is not None:
                hue, sat = current_hs
            else:
                hue, sat = 0.0, 0.0

        rgb = color_util.color_hs_to_RGB(hue, sat)

        brightness = kwargs.get("brightness", self.brightness or 255)
        scale = brightness / 255
        rgb = [max(0, min(255, round(value * scale))) for value in rgb]

        for index in range(3):
            payload[f"ch{self._channel_offset + index}_duty"] = brightness_to_duty(
                rgb[index]
            )
            payload[f"ch{self._channel_offset + index}_enable"] = 1

        await self._async_apply_payload(payload)

    # HELPER: Turn off the RGB light by disabling all three channels
    async def async_turn_off(self, **kwargs) -> None:
        payload = {f"ch{self._channel_offset + index}_enable": 0 for index in range(3)}
        await self._async_apply_payload(payload)


# WHITE light entity class that supports brightness control through a single device channel
class WhiteLightEntity(BaseLEDLightEntity):
    # WHITE entities use brightness-only control.
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    def __init__(
        self,
        coordinator: HAIntegrationCoordinator,
        name: str,
        unique_id: str,
        channel_id: int,
    ) -> None:
        super().__init__(coordinator, name, unique_id)
        self._channel_id = channel_id

    # HELPER: Apply the payload to the device and refresh the coordinator data
    async def _async_apply_payload(self, payload: dict[str, int]) -> None:
        await self.coordinator.async_put_channels(payload)
        await self.coordinator.async_request_refresh()

    @property
    def is_on(self) -> bool:
        # The WHITE light is considered on if its single channel is enabled
        return int(self._channels.get(f"ch{self._channel_id}_enable", 0)) == 1

    @property
    def brightness(self) -> int | None:
        # The brightness is determined by the duty value of the single WHITE channel
        value = int(self._channels.get(f"ch{self._channel_id}_duty", 0))
        return duty_to_brightness(value)

    # HELPER: Turn on the WHITE light and apply brightness settings
    async def async_turn_on(self, **kwargs) -> None:
        # WHITE channels are controlled by a single duty value and enable flag.
        duty = self.coordinator.data["channels"].get(f"ch{self._channel_id}_duty", 0)
        if kwargs.get("brightness") is not None:
            duty = brightness_to_duty(kwargs["brightness"])

        payload = {
            f"ch{self._channel_id}_duty": int(duty),
            f"ch{self._channel_id}_enable": 1,
        }
        await self._async_apply_payload(payload)

    # HELPER: Turn off the WHITE light by disabling its channel
    async def async_turn_off(self, **kwargs) -> None:
        payload = {f"ch{self._channel_id}_enable": 0}
        await self._async_apply_payload(payload)


# Create the light entities based on the device configuration and add them to Home Assistant
async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    config = coordinator.data["config"]
    base_name = entry.data.get(CONF_NAME, DEFAULT_NAME)
    default_prefix = "LEDC"
    entity_prefix = base_name if base_name != DEFAULT_NAME else default_prefix
    entities: list[LightEntity] = []

    # Determine the number of RGB and WHITE outputs from the device configuration
    rgb_outputs = int(config.get("rgb_outputs", 0))
    w_outputs = int(config.get("w_outputs", 0))

    # Create RGB light entities for each configured RGB output, using three channels per RGB light
    for index in range(rgb_outputs):
        entities.append(
            RGBLightEntity(
                coordinator,
                f"{entity_prefix} RGB {index + 1}",
                unique_id=f"{entry.entry_id}_rgb_{index + 1}",
                channel_offset=index * 3,
            )
        )

    # Create WHITE light entities for each configured WHITE output, using one channel per WHITE light
    for index in range(w_outputs):
        channel_id = rgb_outputs * 3 + index
        entities.append(
            WhiteLightEntity(
                coordinator,
                f"{entity_prefix} WHITE {index + 1}",
                unique_id=f"{entry.entry_id}_ch{channel_id}",
                channel_id=channel_id,
            )
        )

    async_add_entities(entities)
