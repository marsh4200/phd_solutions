from __future__ import annotations

import asyncio
import ipaddress
import logging

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components import network
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback

from .const import (
    DOMAIN,
    DEFAULT_HOST,
    DEFAULT_PORT,
    DEFAULT_INPUTS,
    DEFAULT_OUTPUTS,
    CONF_INPUTS,
    CONF_OUTPUTS,
    CONF_MODEL,
    CONF_INPUT_NAMES,
    CONF_OUTPUT_NAMES,
)
from .controller import PHDController
from .scanner import ALL_PORTS, COMMON_PORTS, MAX_TARGETS, hosts_for, parse_ports, scan

_LOGGER = logging.getLogger(__name__)

CONF_SUBNET = "subnet"
CONF_PORTS = "ports"
CONF_DEVICE = "device"
CHOICE_MANUAL = "__manual__"
CHOICE_RESCAN = "__rescan__"
MENU = ["scan", "deep_scan", "manual"]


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

    # ---- Start: choose scan or manual -------------------------------------

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(step_id="user", menu_options=MENU)

    # ---- Scan a subnet on chosen ports ------------------------------------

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

    # ---- Scan all 65,535 ports on one IP -----------------------------------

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

    # ---- Progress while scanning -------------------------------------------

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

    # ---- Pick a result ------------------------------------------------------

    async def async_step_pick(self, user_input=None):
        if user_input is not None:
            choice = user_input[CONF_DEVICE]
            if choice == CHOICE_RESCAN:
                return await self.async_step_user()
            if choice != CHOICE_MANUAL:
                host, port = choice.rsplit(":", 1)
                self._selected = {CONF_HOST: host, CONF_PORT: int(port)}
            return await self.async_step_manual()

        options = {r.key: r.label for r in self._results[:50]}
        options[CHOICE_RESCAN] = "Scan again"
        options[CHOICE_MANUAL] = "Enter IP and port myself"
        default = next(iter(options))

        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema(
                {vol.Required(CONF_DEVICE, default=default): vol.In(options)}
            ),
            description_placeholders={"count": str(len(self._results))},
        )

    # ---- Confirm settings and create the entry ------------------------------

    async def async_step_manual(self, user_input=None):
        errors = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]

            try:
                await PHDController(host, port).async_test_connection()
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{host}:{port}")
                self._abort_if_unique_id_configured()

                inputs = user_input[CONF_INPUTS]
                outputs = user_input[CONF_OUTPUTS]
                return self.async_create_entry(
                    title=f"PHD Solutions ({host})",
                    data={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_INPUTS: inputs,
                        CONF_OUTPUTS: outputs,
                        CONF_MODEL: f"{inputs}x{outputs}",
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=self._selected.get(CONF_HOST, DEFAULT_HOST)): str,
                vol.Required(CONF_PORT, default=self._selected.get(CONF_PORT, DEFAULT_PORT)): int,
                vol.Required(CONF_INPUTS, default=DEFAULT_INPUTS): vol.All(
                    int, vol.Range(min=1, max=16)
                ),
                vol.Required(CONF_OUTPUTS, default=DEFAULT_OUTPUTS): vol.All(
                    int, vol.Range(min=1, max=16)
                ),
            }
        )
        return self.async_show_form(step_id="manual", data_schema=schema, errors=errors)

    # ---- Helpers --------------------------------------------------------------

    async def _local_interfaces(self) -> list[ipaddress.IPv4Interface]:
        found = []
        try:
            adapters = await network.async_get_adapters(self.hass)
        except Exception:  # noqa: BLE001
            return found
        # Enabled adapters first, so the default network is preferred.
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


class PHDOptionsFlow(config_entries.OptionsFlow):
    """Name each input and output, like "DStv" or "Lounge TV"."""

    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        inputs = entry.data.get(CONF_INPUTS, DEFAULT_INPUTS)
        outputs = entry.data.get(CONF_OUTPUTS, DEFAULT_OUTPUTS)
        errors = {}

        if user_input is not None:
            input_names = [user_input[f"input_{i}"].strip() or f"Input {i}" for i in range(1, inputs + 1)]
            output_names = [user_input[f"output_{i}"].strip() or f"Output {i}" for i in range(1, outputs + 1)]
            if len(set(input_names)) != len(input_names):
                errors["base"] = "duplicate_names"
            else:
                return self.async_create_entry(
                    data={CONF_INPUT_NAMES: input_names, CONF_OUTPUT_NAMES: output_names}
                )

        saved_in = entry.options.get(CONF_INPUT_NAMES, [])
        saved_out = entry.options.get(CONF_OUTPUT_NAMES, [])
        fields = {}
        for i in range(1, outputs + 1):
            default = saved_out[i - 1] if i <= len(saved_out) else f"Output {i}"
            fields[vol.Required(f"output_{i}", default=default)] = str
        for i in range(1, inputs + 1):
            default = saved_in[i - 1] if i <= len(saved_in) else f"Input {i}"
            fields[vol.Required(f"input_{i}", default=default)] = str

        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields), errors=errors)
