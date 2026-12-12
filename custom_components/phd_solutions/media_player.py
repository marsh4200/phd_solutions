"""Each output is a media player: sources are the inputs, power and volume go to the TV over CEC."""

from __future__ import annotations

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .entity import PHDEntity
from .matrix import PHDMatrix


async def async_setup_entry(hass, entry, async_add_entities):
    matrix: PHDMatrix = hass.data[DOMAIN][entry.entry_id]["matrix"]
    async_add_entities(PHDOutput(matrix, o) for o in range(1, matrix.outputs + 1))


class PHDOutput(PHDEntity, MediaPlayerEntity, RestoreEntity):
    _attr_name = None  # takes the output device's name, e.g. "Lounge TV"
    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_supported_features = (
        MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.VOLUME_MUTE
    )

    def __init__(self, matrix: PHDMatrix, output: int) -> None:
        super().__init__(matrix, "media_player", f"output_{output}", "output", output)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last and last.attributes.get("input_number"):
            self.matrix.restore_route(self._output, int(last.attributes["input_number"]))

    @property
    def state(self) -> MediaPlayerState:
        data = self.matrix.data
        if data["power"] is False or data["stream"].get(self._output) is False:
            return MediaPlayerState.OFF
        return MediaPlayerState.ON

    @property
    def source_list(self) -> list[str]:
        return self.matrix.input_names

    @property
    def source(self) -> str | None:
        input_ = self.matrix.route_of(self._output)
        return self.matrix.input_names[input_ - 1] if input_ else None

    @property
    def extra_state_attributes(self) -> dict:
        data = self.matrix.data
        return {
            **self.card_attributes,
            "input_number": self.matrix.route_of(self._output),
            "screen_connected": data["out_link"].get(self._output),
            "stream": data["stream"].get(self._output),
        }

    async def async_select_source(self, source: str) -> None:
        if source not in self.matrix.input_names:
            raise HomeAssistantError(f"Unknown input '{source}'")
        await self.matrix.async_route(self._output, self.matrix.input_names.index(source) + 1)

    async def async_turn_on(self) -> None:
        """Wake the matrix if needed, then the TV over CEC."""
        if self.matrix.data["power"] is False:
            await self.matrix.async_power(True)
        await self.matrix.async_cec_tv(self._output, "on")

    async def async_turn_off(self) -> None:
        """Turns off the TV over CEC. The matrix stays on for the other screens."""
        await self.matrix.async_cec_tv(self._output, "off")

    async def async_volume_up(self) -> None:
        await self.matrix.async_cec_tv(self._output, "vol+")

    async def async_volume_down(self) -> None:
        await self.matrix.async_cec_tv(self._output, "vol-")

    async def async_mute_volume(self, mute: bool) -> None:
        await self.matrix.async_cec_tv(self._output, "mute")
