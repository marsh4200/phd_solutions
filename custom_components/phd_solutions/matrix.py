"""Shared state for one PHD Solutions matrix."""

from __future__ import annotations

import logging
from typing import Callable

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DEVICE_NAME, DOMAIN, MANUFACTURER
from .controller import PHDController

_LOGGER = logging.getLogger(__name__)


class PHDMatrix:
    """Remembers routing and power, and tells every entity when it changes."""

    def __init__(
        self,
        entry_id: str,
        controller: PHDController,
        input_names: list[str],
        output_names: list[str],
        id_prefix: str = "phd_matrix",
    ) -> None:
        self.entry_id = entry_id
        self.controller = controller
        self.input_names = input_names
        self.output_names = output_names
        self.id_prefix = id_prefix  # start of every entity ID, e.g. phd_matrix
        self.routes: dict[int, int] = {}  # output number -> input number
        self.power: bool | None = None
        self._listeners: list[Callable[[], None]] = []

    @property
    def inputs(self) -> int:
        return len(self.input_names)

    @property
    def outputs(self) -> int:
        return len(self.output_names)

    @property
    def device_info(self) -> DeviceInfo:
        """The matrix itself: holds the power buttons."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry_id)},
            name=DEVICE_NAME,
            manufacturer=MANUFACTURER,
            model=f"{self.inputs}x{self.outputs} HDMI matrix",
        )

    def output_device_info(self, output: int) -> DeviceInfo:
        """One device per output: its media player and its input buttons."""
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self.entry_id}_output_{output}")},
            name=self.output_names[output - 1],
            manufacturer=MANUFACTURER,
            model=f"Matrix output {output}",
            via_device=(DOMAIN, self.entry_id),
        )

    def add_listener(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(callback)
        return lambda: self._listeners.remove(callback)

    def _notify(self) -> None:
        for callback in list(self._listeners):
            callback()

    async def _send(self, cmd: str) -> None:
        try:
            await self.controller.send_command(cmd)
        except Exception as err:
            raise HomeAssistantError(
                f"Matrix at {self.controller.host} did not accept '{cmd}': {err}"
            ) from err

    async def async_route(self, output: int, input_: int) -> None:
        await self._send(f"s in {input_} av out {output}!")
        self.routes[output] = input_
        self.power = True
        self._notify()

    async def async_power(self, on: bool) -> None:
        await self._send("s power 1!" if on else "s power 0!")
        self.power = on
        self._notify()

    def restore_route(self, output: int, input_: int) -> None:
        """Remember a route from before a restart without sending anything."""
        self.routes.setdefault(output, input_)
        self._notify()
