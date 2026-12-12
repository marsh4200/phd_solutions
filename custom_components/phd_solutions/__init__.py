from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import (
    CARD_URL,
    CONF_COMMANDS,
    CONF_HOST,
    CONF_INPUT_NAMES,
    CONF_INPUTS,
    CONF_OUTPUT_NAMES,
    CONF_OUTPUTS,
    CONF_PORT,
    CONF_PRESET_NAMES,
    DEFAULT_INPUTS,
    DEFAULT_OUTPUTS,
    DOMAIN,
    default_names,
    preset_names,
)
from .controller import PHDController
from .matrix import PHDMatrix

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["media_player", "button", "switch", "select", "binary_sensor"]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARD_FILE = Path(__file__).parent / "www" / "phd-matrix-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the PHD Matrix card and load it on every dashboard."""
    version = "0"
    try:
        version = str(int(CARD_FILE.stat().st_mtime))
    except OSError:
        _LOGGER.warning("PHD Matrix card file is missing: %s", CARD_FILE)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_FILE), False)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    data = entry.data
    entries = hass.config_entries.async_entries(DOMAIN)
    index = next((i for i, e in enumerate(entries) if e.entry_id == entry.entry_id), 0)

    controller = PHDController(data.get(CONF_HOST), data.get(CONF_PORT, 23))
    matrix = PHDMatrix(
        hass,
        entry,
        controller,
        default_names(entry.options.get(CONF_INPUT_NAMES), data.get(CONF_INPUTS, DEFAULT_INPUTS), "Input"),
        default_names(entry.options.get(CONF_OUTPUT_NAMES), data.get(CONF_OUTPUTS, DEFAULT_OUTPUTS), "Output"),
        preset_names(entry.options.get(CONF_PRESET_NAMES)),
        list(entry.options.get(CONF_COMMANDS, [])),
        id_prefix="phd_matrix" if index == 0 else f"phd_matrix_{index + 1}",
    )
    await matrix.async_config_entry_first_refresh()
    hass.data[DOMAIN][entry.entry_id] = {"controller": controller, "matrix": matrix, **data}

    # Version 0.0.x made one switch per route; those are now buttons.
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.domain == "switch" and entity.unique_id.startswith("phd_matrix_"):
            registry.async_remove(entity.entity_id)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
