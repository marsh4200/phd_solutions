"""Press buttons: one per output/input route, plus matrix power on and off."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .const import DOMAIN
from .matrix import PHDMatrix

ICON_INPUT = "mdi:video-input-hdmi"
ICON_ACTIVE = "mdi:check-circle"


async def async_setup_entry(hass, entry, async_add_entities):
    matrix: PHDMatrix = hass.data[DOMAIN][entry.entry_id]["matrix"]

    entities: list[ButtonEntity] = [
        PHDPowerButton(matrix, True),
        PHDPowerButton(matrix, False),
    ]
    for output in range(1, matrix.outputs + 1):
        for input_ in range(1, matrix.inputs + 1):
            entities.append(PHDRouteButton(matrix, output, input_))

    async_add_entities(entities)


class PHDRouteButton(ButtonEntity):
    """Sends input N to output M. Its icon shows a tick while that route is live."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, matrix: PHDMatrix, output: int, input_: int) -> None:
        self._matrix = matrix
        self._output = output
        self._input = input_
        self._attr_name = (
            f"{matrix.output_names[output - 1]} {matrix.input_names[input_ - 1]}"
        )
        self._attr_unique_id = f"{matrix.entry_id}_output_{output}_input_{input_}"
        self._attr_device_info = matrix.device_info

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._matrix.add_listener(self.async_write_ha_state))

    @property
    def icon(self) -> str:
        active = self._matrix.routes.get(self._output) == self._input
        return ICON_ACTIVE if active and self._matrix.power is not False else ICON_INPUT

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "output": self._output,
            "input": self._input,
            "active": self._matrix.routes.get(self._output) == self._input,
        }

    async def async_press(self) -> None:
        await self._matrix.async_route(self._output, self._input)


class PHDPowerButton(ButtonEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, matrix: PHDMatrix, on: bool) -> None:
        self._matrix = matrix
        self._on = on
        self._attr_name = "Power on" if on else "Power off"
        self._attr_icon = "mdi:power" if on else "mdi:power-off"
        self._attr_unique_id = f"{matrix.entry_id}_power_{'on' if on else 'off'}"
        self._attr_device_info = matrix.device_info

    async def async_press(self) -> None:
        await self._matrix.async_power(self._on)
