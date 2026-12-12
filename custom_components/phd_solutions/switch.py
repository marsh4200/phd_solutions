"""Switches: front panel lock and beep on the matrix; video stream on each output."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .entity import PHDEntity
from .matrix import PHDMatrix


async def async_setup_entry(hass, entry, async_add_entities):
    m: PHDMatrix = hass.data[DOMAIN][entry.entry_id]["matrix"]
    entities = [PHDMatrixSwitch(m, "lock"), PHDMatrixSwitch(m, "beep")]
    entities += [PHDStreamSwitch(m, o) for o in range(1, m.outputs + 1)]
    async_add_entities(entities)


class PHDMatrixSwitch(PHDEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, m: PHDMatrix, key: str) -> None:
        super().__init__(m, "switch", f"panel_{key}", key)
        self._key = key
        self._attr_name = "Panel lock" if key == "lock" else "Beep"
        self._attr_icon = "mdi:lock" if key == "lock" else "mdi:volume-high"

    @property
    def is_on(self) -> bool | None:
        return self.matrix.data[self._key]

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(False)

    async def _set(self, on: bool) -> None:
        if self._key == "lock":
            await self.matrix.async_set_lock(on)
        else:
            await self.matrix.async_set_beep(on)


class PHDStreamSwitch(PHDEntity, SwitchEntity):
    """Turns this output's picture on or off (HDMI and HDBaseT together)."""

    _attr_name = "Output stream"
    _attr_icon = "mdi:video"

    def __init__(self, m: PHDMatrix, output: int) -> None:
        super().__init__(m, "switch", f"output_{output}_stream", "stream", output)

    @property
    def is_on(self) -> bool | None:
        return self.matrix.data["stream"].get(self._output, True)

    async def async_turn_on(self, **kwargs) -> None:
        await self.matrix.async_set_stream(self._output, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.matrix.async_set_stream(self._output, False)
