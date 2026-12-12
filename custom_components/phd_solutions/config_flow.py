"""Setup flow for PHD Solutions.

Find the matrix (scan or manual) -> connection settings -> name outputs and
inputs (or skip and finish).
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import uuid

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components import network
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_COMMANDS,
    CONF_INPUT_NAMES,
    CONF_PRESET_NAMES,
    PRESET_COUNT,
    SECTION_PRESETS,
    preset_names,
    CONF_INPUTS,
    CONF_MODEL,
    CONF_NAME,
    CONF_OUTPUT_NAMES,
    CONF_OUTPUTS,
    DEFAULT_HOST,
    DEFAULT_INPUTS,
    DEFAULT_OUTPUTS,
    DEFAULT_PORT,
    DOMAIN,
    SECTION_INPUTS,
    default_names,
)
from .controller import PHDController
from .scanner import ALL_PORTS, COMMON_PORTS, MAX_TARGETS, hosts_for, parse_ports, scan

_LOGGER = logging.getLogger(__name__)

CONF_SUBNET = "subnet"
CONF_PORTS = "ports"
CONF_DEVICE = "device"
CHOICE_MANUAL = "__manual__"
CHOICE_RESCAN = "__rescan__"


# ---- Naming form, shared by setup and Configure -----------------------------


def names_schema(in_names: list[str], out_names: list[str], presets: list[str]) -> vol.Schema:
    """One block per output, then a block for the inputs and one for presets."""
    fields: dict = {}
    for i, name in enumerate(out_names, start=1):
        fields[vol.Required(f"output_{i}")] = section(
            vol.Schema({vol.Required(CONF_NAME, default=name): str}),
            {"collapsed": False},
        )
    fields[vol.Required(SECTION_INPUTS)] = section(
        vol.Schema(
            {vol.Required(f"input_{i}", default=name): str for i, name in enumerate(in_names, start=1)}
        ),
        {"collapsed": False},
    )
    fields[vol.Required(SECTION_PRESETS)] = section(
        vol.Schema(
            {
                vol.Optional(f"preset_{n}", description={"suggested_value": name}): str
                for n, name in enumerate(presets, start=1)
            }
        ),
        {"collapsed": True},
    )
    return vol.Schema(fields)


def parse_names(user_input: dict, inputs: int, outputs: int) -> tuple[list[str], list[str], list[str]]:
    out_raw = [user_input.get(f"output_{i}", {}).get(CONF_NAME, "") for i in range(1, outputs + 1)]
    in_raw = [user_input.get(SECTION_INPUTS, {}).get(f"input_{i}", "") for i in range(1, inputs + 1)]
    pre_raw = [user_input.get(SECTION_PRESETS, {}).get(f"preset_{n}", "") for n in range(1, PRESET_COUNT + 1)]
    return (
        default_names(in_raw, inputs, "Input"),
        default_names(out_raw, outputs, "Output"),
        preset_names(pre_raw),
    )


def names_error(in_names: list[str], out_names: list[str]) -> str | None:
    if len(set(in_names)) != len(in_names):
        return "duplicate_inputs"
    if len(set(out_names)) != len(out_names):
        return "duplicate_outputs"
    return None


# ---- Setup flow --------------------------------------------------------------


class PHDConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for PHD Solutions."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return PHDOptionsFlow()

    def __init__(self) -> None:
        self._scan_task: asyncio.Task | None = None
        self._scan_hosts: list[str] = []
        self._scan_ports: list[int] = []
        self._results = []
        self._selected: dict = {}
        self._data: dict = {}

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(
            step_id="user", menu_options=["scan", "deep_scan", "connection"]
        )

    # Scan a subnet on chosen ports

    async def async_step_scan(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                hosts = hosts_for([user_input[CONF_SUBNET]], exclude=await self._own_ips())
                ports = parse_ports(user_input[CONF_PORTS])
            except ValueError:
                errors["base"] = "invalid_scan"
            else:
                if len(hosts) * len(ports) > MAX_TARGETS:
                    errors["base"] = "scan_too_big"
                else:
                    self._scan_hosts, self._scan_ports = hosts, ports
                    return await self.async_step_scanning()

        schema = vol.Schema(
            {
                vol.Required(CONF_SUBNET, default=await self._default_subnet()): str,
                vol.Required(CONF_PORTS, default=",".join(map(str, COMMON_PORTS))): str,
            }
        )
        return self.async_show_form(step_id="scan", data_schema=schema, errors=errors)

    # Scan all 65,535 ports on one IP

    async def async_step_deep_scan(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                self._scan_hosts = hosts_for([f"{user_input[CONF_HOST].strip()}/32"])
            except ValueError:
                errors["base"] = "invalid_scan"
            else:
                self._scan_ports = ALL_PORTS
                return await self.async_step_scanning()

        schema = vol.Schema({vol.Required(CONF_HOST): str})
        return self.async_show_form(step_id="deep_scan", data_schema=schema, errors=errors)

    # Progress while scanning

    async def async_step_scanning(self, user_input=None):
        if self._scan_task is None:
            self._scan_task = self.hass.async_create_task(self._async_run_scan())

        if not self._scan_task.done():
            return self.async_show_progress(
                step_id="scanning",
                progress_action="scanning",
                progress_task=self._scan_task,
                description_placeholders={
                    "targets": f"{len(self._scan_hosts) * len(self._scan_ports):,}"
                },
            )

        try:
            self._results = self._scan_task.result()
        except Exception:  # noqa: BLE001
            _LOGGER.exception("PHD Solutions network scan failed")
            self._results = []
        self._scan_task = None
        return self.async_show_progress_done(next_step_id="pick")

    async def _async_run_scan(self):
        def report(fraction: float) -> None:
            if hasattr(self, "async_update_progress"):
                self.async_update_progress(fraction)

        return await scan(self._scan_hosts, self._scan_ports, progress=report)

    # Pick a scan result

    async def async_step_pick(self, user_input=None):
        if user_input is not None:
            choice = user_input[CONF_DEVICE]
            if choice == CHOICE_RESCAN:
                return await self.async_step_user()
            if choice != CHOICE_MANUAL:
                host, port = choice.rsplit(":", 1)
                self._selected = {CONF_HOST: host, CONF_PORT: int(port)}
            return await self.async_step_connection()

        options = {r.key: r.label for r in self._results[:50]}
        options[CHOICE_RESCAN] = "Scan again"
        options[CHOICE_MANUAL] = "Enter IP address and port myself"

        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema(
                {vol.Required(CONF_DEVICE, default=next(iter(options))): vol.In(options)}
            ),
            description_placeholders={"count": str(len(self._results))},
        )

    # Connection settings

    async def async_step_connection(self, user_input=None):
        errors = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]

            await self.async_set_unique_id(f"{host}:{port}")
            self._abort_if_unique_id_configured()

            try:
                await PHDController(host, port).async_test_connection()
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
            else:
                inputs = user_input[CONF_INPUTS]
                outputs = user_input[CONF_OUTPUTS]
                self._data = {
                    CONF_HOST: host,
                    CONF_PORT: port,
                    CONF_INPUTS: inputs,
                    CONF_OUTPUTS: outputs,
                    CONF_MODEL: f"{inputs}x{outputs}",
                }
                return await self.async_step_name_menu()

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=self._selected.get(CONF_HOST, DEFAULT_HOST)): str,
                vol.Required(CONF_PORT, default=self._selected.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Required(CONF_INPUTS, default=DEFAULT_INPUTS): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=16)
                ),
                vol.Required(CONF_OUTPUTS, default=DEFAULT_OUTPUTS): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=16)
                ),
            }
        )
        return self.async_show_form(step_id="connection", data_schema=schema, errors=errors)

    # Name outputs and inputs, or skip

    async def async_step_name_menu(self, user_input=None):
        return self.async_show_menu(
            step_id="name_menu",
            menu_options=["names", "finish"],
            description_placeholders={"host": self._data[CONF_HOST]},
        )

    async def async_step_names(self, user_input=None):
        inputs, outputs = self._data[CONF_INPUTS], self._data[CONF_OUTPUTS]
        errors = {}

        presets = preset_names(None)
        if user_input is not None:
            in_names, out_names, presets = parse_names(user_input, inputs, outputs)
            if error := names_error(in_names, out_names):
                errors["base"] = error
            else:
                return self._create(in_names, out_names, presets)
        else:
            in_names = default_names(None, inputs, "Input")
            out_names = default_names(None, outputs, "Output")

        return self.async_show_form(
            step_id="names", data_schema=names_schema(in_names, out_names, presets), errors=errors
        )

    async def async_step_finish(self, user_input=None):
        return self._create(
            default_names(None, self._data[CONF_INPUTS], "Input"),
            default_names(None, self._data[CONF_OUTPUTS], "Output"),
            preset_names(None),
        )

    def _create(self, in_names: list[str], out_names: list[str], presets: list[str]):
        return self.async_create_entry(
            title=f"PHD Matrix {self._data[CONF_MODEL]} ({self._data[CONF_HOST]})",
            data=self._data,
            options={
                CONF_INPUT_NAMES: in_names,
                CONF_OUTPUT_NAMES: out_names,
                CONF_PRESET_NAMES: presets,
                CONF_COMMANDS: [],
            },
        )

    # Helpers

    async def _local_interfaces(self) -> list[ipaddress.IPv4Interface]:
        found = []
        try:
            adapters = await network.async_get_adapters(self.hass)
        except Exception:  # noqa: BLE001
            return found
        for adapter in sorted(adapters, key=lambda a: not a.get("enabled")):
            for ip in adapter.get("ipv4", []):
                iface = ipaddress.ip_interface(f"{ip['address']}/{ip['network_prefix']}")
                if not iface.ip.is_loopback and not iface.ip.is_link_local:
                    found.append(iface)
        return found

    async def _own_ips(self) -> list[str]:
        return [str(i.ip) for i in await self._local_interfaces()]

    async def _default_subnet(self) -> str:
        for iface in await self._local_interfaces():
            net = iface.network
            if net.prefixlen < 24:
                net = ipaddress.ip_interface(f"{iface.ip}/24").network
            return str(net)
        return "192.168.1.0/24"


# ---- Configure (after setup) ---------------------------------------------------

BAUD_RATES = ["9600", "19200", "38400", "57600", "115200", "4800"]


class PHDOptionsFlow(config_entries.OptionsFlow):
    """Rename things, and add or remove custom serial commands."""

    def _counts(self) -> tuple[int, int]:
        data = self.config_entry.data
        return data.get(CONF_INPUTS, DEFAULT_INPUTS), data.get(CONF_OUTPUTS, DEFAULT_OUTPUTS)

    def _save(self, **changes):
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    def _output_names(self) -> list[str]:
        return default_names(self.config_entry.options.get(CONF_OUTPUT_NAMES), self._counts()[1], "Output")

    async def async_step_init(self, user_input=None):
        menu = ["names", "add_command"]
        if self.config_entry.options.get(CONF_COMMANDS):
            menu.append("remove_command")
        return self.async_show_menu(step_id="init", menu_options=menu)

    async def async_step_names(self, user_input=None):
        options = self.config_entry.options
        inputs, outputs = self._counts()
        errors = {}

        if user_input is not None:
            in_names, out_names, presets = parse_names(user_input, inputs, outputs)
            if error := names_error(in_names, out_names):
                errors["base"] = error
            else:
                return self._save(
                    **{CONF_INPUT_NAMES: in_names, CONF_OUTPUT_NAMES: out_names, CONF_PRESET_NAMES: presets}
                )
        else:
            in_names = default_names(options.get(CONF_INPUT_NAMES), inputs, "Input")
            out_names = default_names(options.get(CONF_OUTPUT_NAMES), outputs, "Output")
            presets = preset_names(options.get(CONF_PRESET_NAMES))

        return self.async_show_form(
            step_id="names", data_schema=names_schema(in_names, out_names, presets), errors=errors
        )

    async def async_step_add_command(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = user_input["data"].strip()
            if not data:
                errors["data"] = "empty_command"
            elif "!" in data:
                errors["data"] = "exclamation"
            elif user_input["format"] == "hex" and not all(
                c in "0123456789abcdefABCDEF " for c in data
            ):
                errors["data"] = "bad_hex"
            else:
                command = {
                    "id": uuid.uuid4().hex[:8],
                    "name": user_input[CONF_NAME].strip(),
                    "output": int(user_input["output"]),
                    "format": user_input["format"],
                    "data": data,
                    "baud": int(user_input["baud"]),
                }
                commands = [*self.config_entry.options.get(CONF_COMMANDS, []), command]
                return self._save(**{CONF_COMMANDS: commands})

        outputs = [
            SelectOptionDict(value=str(i), label=name)
            for i, name in enumerate(self._output_names(), start=1)
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): str,
                vol.Required("output", default="1"): SelectSelector(
                    SelectSelectorConfig(options=outputs, mode=SelectSelectorMode.DROPDOWN)
                ),
                vol.Required("format", default="ascii"): SelectSelector(
                    SelectSelectorConfig(
                        options=["ascii", "hex"], translation_key="format", mode=SelectSelectorMode.LIST
                    )
                ),
                vol.Required("data"): str,
                vol.Required("baud", default="9600"): SelectSelector(
                    SelectSelectorConfig(options=BAUD_RATES, mode=SelectSelectorMode.DROPDOWN)
                ),
            }
        )
        if user_input is not None:
            schema = self.add_suggested_values_to_schema(schema, user_input)
        return self.async_show_form(step_id="add_command", data_schema=schema, errors=errors)

    async def async_step_remove_command(self, user_input=None):
        commands = self.config_entry.options.get(CONF_COMMANDS, [])
        if user_input is not None:
            remove = set(user_input.get("commands", []))
            return self._save(**{CONF_COMMANDS: [c for c in commands if c["id"] not in remove]})

        names = self._output_names()
        choices = [
            SelectOptionDict(
                value=c["id"],
                label=f"{c['name']} ({names[int(c['output']) - 1] if int(c['output']) <= len(names) else 'output ' + str(c['output'])})",
            )
            for c in commands
        ]
        schema = vol.Schema(
            {
                vol.Optional("commands", default=[]): SelectSelector(
                    SelectSelectorConfig(options=choices, multiple=True, mode=SelectSelectorMode.LIST)
                )
            }
        )
        return self.async_show_form(step_id="remove_command", data_schema=schema)
