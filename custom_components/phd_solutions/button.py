"""Press buttons.

Matrix device: power on and off, and presets.
Each output device: one button per input, TV CEC, source CEC, and custom serial commands.
"""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .const import DOMAIN, SOURCE_CEC, TV_CEC
from .entity import PHDEntity
from .matrix import PHDMatrix

ICON_INPUT = "mdi:video-input-hdmi"
ICON_ACTIVE = "mdi:check-circle"


async def async_setup_entry(hass, entry, async_add_entities):
    m: PHDMatrix = hass.data[DOMAIN][entry.entry_id]["matrix"]

    entities: list[ButtonEntity] = [PHDPowerButton(m, True), PHDPowerButton(m, False)]
    entities += [
        PHDPresetButton(m, n, name) for n, name in enumerate(m.preset_names, start=1) if name
    ]
    for o in range(1, m.outputs + 1):
        entities += [PHDRouteButton(m, o, i) for i in range(1, m.inputs + 1)]
        entities += [PHDCecButton(m, o, key, spec, tv=True) for key, spec in TV_CEC.items()]
        entities += [PHDCecButton(m, o, key, spec, tv=False) for key, spec in SOURCE_CEC.items()]
    entities += [PHDSerialButton(m, cmd) for cmd in m.commands if int(cmd["output"]) <= m.outputs]

    async_add_entities(entities)


class PHDRouteButton(PHDEntity, ButtonEntity):
    """Sends an input to this output. Icon shows a tick while that input is live."""

    def __init__(self, m: PHDMatrix, output: int, input_: int) -> None:
        super().__init__(m, "button", f"output_{output}_input_{input_}", "route", output)
        self._input = input_
        self._attr_name = m.input_names[input_ - 1]

    @property
    def _active(self) -> bool:
        return self.matrix.route_of(self._output) == self._input and self.matrix.data["power"] is not False

    @property
    def icon(self) -> str:
        return ICON_ACTIVE if self._active else ICON_INPUT

    @property
    def extra_state_attributes(self) -> dict:
        return {
            **self.card_attributes,
            "input": self._input,
            "input_name": self.matrix.input_names[self._input - 1],
            "input_connected": self.matrix.data["in_link"].get(self._input),
            "active": self._active,
        }

    async def async_press(self) -> None:
        await self.matrix.async_route(self._output, self._input)


class PHDCecButton(PHDEntity, ButtonEntity):
    """TV CEC goes to this output's screen; source CEC goes to whatever input it's watching."""

    def __init__(self, m: PHDMatrix, output: int, key: str, spec: tuple, tv: bool) -> None:
        name, icon, keyword = spec
        super().__init__(m, "button", f"output_{output}_{key}", "cec_tv" if tv else "cec_source", output)
        self._attr_name = name
        self._attr_icon = icon
        self._keyword = keyword
        self._key = key
        self._tv = tv

    @property
    def extra_state_attributes(self) -> dict:
        return {**self.card_attributes, "cec_key": self._key, "label": self._attr_name}

    async def async_press(self) -> None:
        if self._tv:
            await self.matrix.async_cec_tv(self._output, self._keyword)
        else:
            await self.matrix.async_cec_source(self._output, self._keyword)


class PHDSerialButton(PHDEntity, ButtonEntity):
    """A custom serial command saved under Configure, sent out of an HDBaseT receiver."""

    _attr_icon = "mdi:console-line"

    def __init__(self, m: PHDMatrix, command: dict) -> None:
        output = int(command["output"])
        super().__init__(m, "button", f"output_{output}_cmd_{command['id']}", "serial", output)
        self._command = command
        self._attr_name = command["name"]

    async def async_press(self) -> None:
        await self.matrix.async_send_serial(self._command)


class PHDPresetButton(PHDEntity, ButtonEntity):
    _attr_icon = "mdi:play-box-multiple"

    def __init__(self, m: PHDMatrix, number: int, name: str) -> None:
        super().__init__(m, "button", f"preset_{number}", "preset")
        self._number = number
        self._attr_name = name

    @property
    def extra_state_attributes(self) -> dict:
        return {**self.card_attributes, "preset": self._number}

    async def async_press(self) -> None:
        await self.matrix.async_recall_preset(self._number)


class PHDPowerButton(PHDEntity, ButtonEntity):
    def __init__(self, m: PHDMatrix, on: bool) -> None:
        state = "on" if on else "off"
        super().__init__(m, "button", f"power_{state}", f"power_{state}")
        self._on = on
        self._attr_name = f"Power {state}"
        self._attr_icon = "mdi:power" if on else "mdi:power-off"

    @property
    def extra_state_attributes(self) -> dict:
        return {**self.card_attributes, "matrix_power": self.matrix.data["power"], "host": self.matrix.controller.host}

    async def async_press(self) -> None:
        await self.matrix.async_power(self._on)
