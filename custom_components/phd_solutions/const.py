DOMAIN = "phd_solutions"

DEFAULT_HOST = ""
DEFAULT_PORT = 23
DEFAULT_INPUTS = 8
DEFAULT_OUTPUTS = 8
POLL_SECONDS = 10

CONF_HOST = "host"
CONF_PORT = "port"
CONF_INPUTS = "inputs"
CONF_OUTPUTS = "outputs"
CONF_MODEL = "model"
CONF_INPUT_NAMES = "input_names"
CONF_OUTPUT_NAMES = "output_names"
CONF_PRESET_NAMES = "preset_names"
CONF_COMMANDS = "commands"
CONF_NAME = "name"

SECTION_INPUTS = "inputs_block"
SECTION_PRESETS = "presets_block"
PRESET_COUNT = 8

DEVICE_NAME = "PHD Matrix"
MANUFACTURER = "PHD Solutions"

CARD_URL = "/phd_solutions/phd-matrix-card.js"

# Scaler modes: (option shown in HA, value sent to the matrix)
SCALER_MODES = {"Bypass": 1, "4K to 1080p": 2, "Auto": 3}

TV_CEC = {  # button key: (name, icon, matrix keyword)
    "tv_on": ("TV on", "mdi:television", "on"),
    "tv_off": ("TV off", "mdi:television-off", "off"),
    "tv_vol_down": ("Volume down", "mdi:volume-minus", "vol-"),
    "tv_vol_up": ("Volume up", "mdi:volume-plus", "vol+"),
    "tv_mute": ("Mute", "mdi:volume-mute", "mute"),
    "tv_active": ("Active source", "mdi:import", "active"),
}

SOURCE_CEC = {
    "src_menu": ("Source menu", "mdi:menu", "menu"),
    "src_rew": ("Source rewind", "mdi:rewind", "rew"),
    "src_play": ("Source play", "mdi:play", "play"),
    "src_pause": ("Source pause", "mdi:pause", "pause"),
    "src_stop": ("Source stop", "mdi:stop", "stop"),
    "src_ff": ("Source fast forward", "mdi:fast-forward", "ff"),
    "src_prev": ("Source previous", "mdi:skip-previous", "previous"),
    "src_next": ("Source next", "mdi:skip-next", "next"),
}


def default_names(saved, count: int, prefix: str) -> list[str]:
    """Saved names padded with 'Input 1', 'Output 2' and so on."""
    saved = list(saved or [])
    return [
        saved[i].strip() if i < len(saved) and saved[i] and saved[i].strip() else f"{prefix} {i + 1}"
        for i in range(count)
    ]


def preset_names(saved) -> list[str]:
    """Eight preset names; an empty name means that preset is not shown."""
    saved = list(saved or [])
    return [(saved[i] or "").strip() if i < len(saved) else "" for i in range(PRESET_COUNT)]
