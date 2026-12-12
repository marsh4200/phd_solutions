"""Polls the matrix and sends commands; every entity reads its state from here."""

from __future__ import annotations

import asyncio
import copy
import logging
from datetime import timedelta

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import protocol
from .const import DEVICE_NAME, DOMAIN, MANUFACTURER, POLL_SECONDS
from .controller import PHDController

_LOGGER = logging.getLogger(__name__)
SLOW_POLL_EVERY = 6  # stream and scaler are read every 6th poll (about once a minute)


def _empty() -> dict:
    return {
        "routes": {},    # output -> input
        "power": None,
        "in_link": {},   # input -> connected
        "out_link": {},  # output -> connected
        "lock": None,
        "beep": None,
        "stream": {},    # output -> on
        "scaler": {},    # output -> 1 bypass, 2 4K to 1080p, 3 auto
    }


class PHDMatrix(DataUpdateCoordinator[dict]):
    def __init__(
        self,
        hass,
        entry,
        controller: PHDController,
        input_names: list[str],
        output_names: list[str],
        preset_names: list[str],
        commands: list[dict],
        id_prefix: str = "phd_matrix",
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"PHD Matrix {controller.host}",
            update_interval=timedelta(seconds=POLL_SECONDS),
        )
        self.entry_id = entry.entry_id
        self.controller = controller
        self.input_names = input_names
        self.output_names = output_names
        self.preset_names = preset_names
        self.commands = commands
        self.id_prefix = id_prefix
        self.data = _empty()
        self._polls = 0

    # ---- Info ------------------------------------------------------------------

    @property
    def inputs(self) -> int:
        return len(self.input_names)

    @property
    def outputs(self) -> int:
        return len(self.output_names)

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry_id)},
            name=DEVICE_NAME,
            manufacturer=MANUFACTURER,
            model=f"{self.inputs}x{self.outputs} HDMI matrix",
        )

    def output_device_info(self, output: int) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self.entry_id}_output_{output}")},
            name=self.output_names[output - 1],
            manufacturer=MANUFACTURER,
            model=f"Matrix output {output}",
            via_device=(DOMAIN, self.entry_id),
        )

    def route_of(self, output: int) -> int | None:
        return self.data["routes"].get(output)

    # ---- Polling -----------------------------------------------------------------

    async def _async_update_data(self) -> dict:
        slow = self._polls % SLOW_POLL_EVERY == 0
        self._polls += 1
        cmds = protocol.POLL_FAST + (protocol.poll_slow(self.outputs) if slow else [])

        try:
            replies = await self.controller.exchange(cmds)
        except (OSError, asyncio.TimeoutError, ValueError) as err:
            raise UpdateFailed(f"Matrix at {self.controller.host} did not answer: {err}") from err

        data = copy.deepcopy(self.data)
        data["routes"].update(
            {o: i for o, i in protocol.parse_routes(replies[0]).items() if o <= self.outputs}
        )
        for key, reply in (("power", replies[1]), ("lock", replies[4]), ("beep", replies[5])):
            value = protocol.parse_on_off(reply, key)
            if value is not None:
                data[key] = value
        in_link, _ = protocol.parse_links(replies[2])
        _, out_link = protocol.parse_links(replies[3])
        data["in_link"].update(in_link)
        data["out_link"].update(out_link)

        if slow:
            for y in range(1, self.outputs + 1):
                stream = protocol.parse_stream(replies[len(protocol.POLL_FAST) + 2 * (y - 1)])
                scaler = protocol.parse_scaler(replies[len(protocol.POLL_FAST) + 2 * (y - 1) + 1])
                if stream is not None:
                    data["stream"][y] = stream
                if scaler is not None:
                    data["scaler"][y] = scaler
        return data

    # ---- Commands ----------------------------------------------------------------

    async def _send(self, *cmds: str) -> None:
        try:
            await self.controller.exchange(list(cmds))
        except Exception as err:
            raise HomeAssistantError(
                f"Matrix at {self.controller.host} did not accept {', '.join(cmds)}: {err}"
            ) from err

    def _changed(self) -> None:
        self.async_update_listeners()

    async def async_route(self, output: int, input_: int) -> None:
        """Output 0 sends the input to every output."""
        await self._send(protocol.route(input_, output))
        targets = range(1, self.outputs + 1) if output == 0 else [output]
        for o in targets:
            self.data["routes"][o] = input_
        self.data["power"] = True
        self._changed()

    async def async_power(self, on: bool) -> None:
        await self._send(protocol.power(on))
        self.data["power"] = on
        self._changed()

    async def async_set_lock(self, on: bool) -> None:
        await self._send(protocol.lock(on))
        self.data["lock"] = on
        self._changed()

    async def async_set_beep(self, on: bool) -> None:
        await self._send(protocol.beep(on))
        self.data["beep"] = on
        self._changed()

    async def async_set_stream(self, output: int, on: bool) -> None:
        await self._send(*protocol.stream(output, on))
        self.data["stream"][output] = on
        self._changed()

    async def async_set_scaler(self, output: int, mode: int) -> None:
        await self._send(*protocol.scaler(output, mode))
        self.data["scaler"][output] = mode
        self._changed()

    async def async_recall_preset(self, number: int) -> None:
        await self._send(protocol.recall_preset(number))
        await self.async_request_refresh()

    async def async_cec_tv(self, output: int, keyword: str) -> None:
        await self._send(*protocol.cec_tv(output, keyword))

    async def async_cec_source(self, output: int, keyword: str) -> None:
        input_ = self.route_of(output)
        if not input_:
            raise HomeAssistantError(
                f"{self.output_names[output - 1]} has no known input yet, so there's no source to control"
            )
        await self._send(protocol.cec_source(input_, keyword))

    async def async_send_serial(self, command: dict) -> None:
        await self._send(
            *protocol.uart(
                int(command["output"]),
                command["data"],
                command.get("format") == "hex",
                int(command["baud"]) if command.get("baud") else None,
            )
        )

    def restore_route(self, output: int, input_: int) -> None:
        """Use the route from before a restart until the first poll answers."""
        self.data["routes"].setdefault(output, input_)
