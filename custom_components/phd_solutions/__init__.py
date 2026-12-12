from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_HOST,
    CONF_INPUT_NAMES,
    CONF_INPUTS,
    CONF_OUTPUT_NAMES,
    CONF_OUTPUTS,
    CONF_PORT,
    DEFAULT_INPUTS,
    DEFAULT_OUTPUTS,
    DOMAIN,
    default_names,
)
from .controller import PHDController
from .matrix import PHDMatrix

PLATFORMS = ["media_player", "button"]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    data = entry.data
    entries = hass.config_entries.async_entries(DOMAIN)
    index = next((i for i, e in enumerate(entries) if e.entry_id == entry.entry_id), 0)

    controller = PHDController(data.get(CONF_HOST), data.get(CONF_PORT, 23))
    matrix = PHDMatrix(
        entry.entry_id,
        controller,
        default_names(entry.options.get(CONF_INPUT_NAMES), data.get(CONF_INPUTS, DEFAULT_INPUTS), "Input"),
        default_names(entry.options.get(CONF_OUTPUT_NAMES), data.get(CONF_OUTPUTS, DEFAULT_OUTPUTS), "Output"),
        id_prefix="phd_matrix" if index == 0 else f"phd_matrix_{index + 1}",
    )
    hass.data[DOMAIN][entry.entry_id] = {"controller": controller, "matrix": matrix, **data}

    # Older versions made switches; those are replaced by buttons.
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.domain == "switch":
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
