"""Connected sensors: one per output (is a screen plugged in) and one per input (is a source plugged in)."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .entity import PHDEntity
from .matrix import PHDMatrix


async def async_setup_entry(hass, entry, async_add_entities):
    m: PHDMatrix = hass.data[DOMAIN][entry.entry_id]["matrix"]
    entities = [PHDScreenConnected(m, o) for o in range(1, m.outputs + 1)]
    entities += [PHDSourceConnected(m, i) for i in range(1, m.inputs + 1)]
    async_add_entities(entities)


class PHDScreenConnected(PHDEntity, BinarySensorEntity):
    _attr_name = "Screen connected"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, m: PHDMatrix, output: int) -> None:
        super().__init__(m, "binary_sensor", f"output_{output}_connected", "screen_link", output)

    @property
    def is_on(self) -> bool | None:
        return self.matrix.data["out_link"].get(self._output)


class PHDSourceConnected(PHDEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, m: PHDMatrix, input_: int) -> None:
        super().__init__(m, "binary_sensor", f"input_{input_}_connected", "source_link")
        self._input = input_
        self._attr_name = f"{m.input_names[input_ - 1]} connected"

    @property
    def is_on(self) -> bool | None:
        return self.matrix.data["in_link"].get(self._input)

    @property
    def extra_state_attributes(self) -> dict:
        return {**self.card_attributes, "input": self._input}
