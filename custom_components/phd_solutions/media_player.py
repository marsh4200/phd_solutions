"""Each matrix output is a media player; its source list is the inputs."""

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
from .matrix import PHDMatrix


async def async_setup_entry(hass, entry, async_add_entities):
    matrix: PHDMatrix = hass.data[DOMAIN][entry.entry_id]["matrix"]
    async_add_entities(
        PHDOutput(matrix, output) for output in range(1, matrix.outputs + 1)
    )


class PHDOutput(MediaPlayerEntity, RestoreEntity):
    _attr_has_entity_name = True
    _attr_name = None  # takes the output device's name, e.g. "Lounge TV"
    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_should_poll = False
    _attr_supported_features = (
        MediaPlayerEntityFeature.SELECT_SOURCE | MediaPlayerEntityFeature.TURN_ON
    )

    def __init__(self, matrix: PHDMatrix, output: int) -> None:
        self._matrix = matrix
        self._output = output
        self._attr_unique_id = f"{matrix.entry_id}_output_{output}"
        self._attr_device_info = matrix.output_device_info(output)
        # Fixed entity ID so dashboards keep working when outputs are renamed.
        self.entity_id = f"media_player.{matrix.id_prefix}_output_{output}"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._matrix.add_listener(self.async_write_ha_state))

        last = await self.async_get_last_state()
        if last and last.attributes.get("input_number"):
            self._matrix.restore_route(self._output, int(last.attributes["input_number"]))

    @property
    def state(self) -> MediaPlayerState:
        return MediaPlayerState.OFF if self._matrix.power is False else MediaPlayerState.ON

    @property
    def source_list(self) -> list[str]:
        return self._matrix.input_names

    @property
    def source(self) -> str | None:
        input_ = self._matrix.routes.get(self._output)
        return self._matrix.input_names[input_ - 1] if input_ else None

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "output": self._output,
            "input_number": self._matrix.routes.get(self._output),
        }

    async def async_select_source(self, source: str) -> None:
        if source not in self._matrix.input_names:
            raise HomeAssistantError(f"Unknown input '{source}'")
        await self._matrix.async_route(
            self._output, self._matrix.input_names.index(source) + 1
        )

    async def async_turn_on(self) -> None:
        await self._matrix.async_power(True)
