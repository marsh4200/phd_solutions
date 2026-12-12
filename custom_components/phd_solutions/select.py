"""Selects: scaler mode per output, and 'All outputs' on the matrix to send one input everywhere."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN, SCALER_MODES
from .entity import PHDEntity
from .matrix import PHDMatrix

MIXED = "Mixed"


async def async_setup_entry(hass, entry, async_add_entities):
    m: PHDMatrix = hass.data[DOMAIN][entry.entry_id]["matrix"]
    entities = [PHDAllOutputs(m)]
    entities += [PHDScaler(m, o) for o in range(1, m.outputs + 1)]
    async_add_entities(entities)


class PHDScaler(PHDEntity, SelectEntity):
    _attr_name = "Scaler"
    _attr_icon = "mdi:resize"
    _attr_options = list(SCALER_MODES)

    def __init__(self, m: PHDMatrix, output: int) -> None:
        super().__init__(m, "select", f"output_{output}_scaler", "scaler", output)

    @property
    def current_option(self) -> str | None:
        mode = self.matrix.data["scaler"].get(self._output)
        return next((name for name, value in SCALER_MODES.items() if value == mode), None)

    async def async_select_option(self, option: str) -> None:
        await self.matrix.async_set_scaler(self._output, SCALER_MODES[option])


class PHDAllOutputs(PHDEntity, SelectEntity):
    """Pick an input to send it to every output at once."""

    _attr_name = "All outputs"
    _attr_icon = "mdi:television-shimmer"

    def __init__(self, m: PHDMatrix) -> None:
        super().__init__(m, "select", "all_outputs", "all_outputs")
        self._attr_options = [*m.input_names, MIXED]

    @property
    def current_option(self) -> str:
        routes = {self.matrix.route_of(o) for o in range(1, self.matrix.outputs + 1)}
        if len(routes) == 1 and None not in routes:
            return self.matrix.input_names[routes.pop() - 1]
        return MIXED

    async def async_select_option(self, option: str) -> None:
        if option == MIXED:
            return
        if option not in self.matrix.input_names:
            raise HomeAssistantError(f"Unknown input '{option}'")
        await self.matrix.async_route(0, self.matrix.input_names.index(option) + 1)
