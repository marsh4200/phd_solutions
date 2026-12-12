DOMAIN = "phd_solutions"

DEFAULT_HOST = ""
DEFAULT_PORT = 23
DEFAULT_INPUTS = 4
DEFAULT_OUTPUTS = 4

CONF_HOST = "host"
CONF_PORT = "port"
CONF_INPUTS = "inputs"
CONF_OUTPUTS = "outputs"
CONF_MODEL = "model"
CONF_INPUT_NAMES = "input_names"
CONF_OUTPUT_NAMES = "output_names"

DEVICE_NAME = "PHD Matrix"
MANUFACTURER = "PHD Solutions"

CONF_NAME = "name"
SECTION_INPUTS = "inputs_block"


def default_names(saved, count: int, prefix: str) -> list[str]:
    """Saved names padded with 'Input 1', 'Output 2' and so on."""
    saved = list(saved or [])
    return [
        saved[i].strip() if i < len(saved) and saved[i] and saved[i].strip() else f"{prefix} {i + 1}"
        for i in range(count)
    ]
