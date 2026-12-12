"""PHD MXC-4K888-HDT150 command builders and reply parsers.

From the user manual: commands end with '!', x = input, y = output, z = value.
Parsers are lenient: if a reply doesn't match, they return None (or empty)
and the integration keeps what it already knew.
"""

from __future__ import annotations

import re

# ---- Commands ---------------------------------------------------------------


def route(input_: int, output: int) -> str:
    return f"s in {input_} av out {output}!"  # output 0 = all outputs


def power(on: bool) -> str:
    return f"s power {1 if on else 0}!"


def lock(on: bool) -> str:
    return f"s lock {1 if on else 0}!"


def beep(on: bool) -> str:
    return f"s beep {1 if on else 0}!"


def stream(output: int, on: bool) -> list[str]:
    z = 1 if on else 0
    return [f"s hdmi {output} stream {z}!", f"s hdbt {output} stream {z}!"]


def scaler(output: int, mode: int) -> list[str]:
    return [f"s hdmi {output} scaler {mode}!", f"s hdbt {output} scaler {mode}!"]


def recall_preset(number: int) -> str:
    return f"s recall preset {number}!"


def cec_tv(output: int, keyword: str) -> list[str]:
    """TV CEC goes out of both the HDMI and HDBaseT port of an output."""
    return [f"s cec hdmi out {output} {keyword}!", f"s cec hdbt out {output} {keyword}!"]


def cec_source(input_: int, keyword: str) -> str:
    return f"s cec in {input_} {keyword}!"


def uart(output: int, data: str, hex_data: bool, baud: int | None) -> list[str]:
    """Serial data out of an HDBaseT receiver. type 1 = hex, 0 = ASCII."""
    cmds = []
    if baud:
        cmds.append(f"s uart {output} baudrate {baud}!")
    cmds.append(f"s uart {output} type {1 if hex_data else 0} senddata {data} end!")
    return cmds


POLL_FAST = ["r av out 0!", "r power!", "r link in 0!", "r link out 0!", "r lock!", "r beep!"]


def poll_slow(outputs: int) -> list[str]:
    cmds = []
    for y in range(1, outputs + 1):
        cmds += [f"r hdmi {y} stream!", f"r hdmi {y} scaler!"]
    return cmds


# ---- Replies ----------------------------------------------------------------

_ROUTE = re.compile(r"input\s*(\d+)\s*-+\s*>\s*output\s*(\d+)", re.I)
_LINK = re.compile(r"(hdmi|hdbt)\s*(input|output)\s*(\d+)\s*:?\s*(dis)?connect", re.I)


def parse_routes(text: str) -> dict[int, int]:
    """'input 1 -> output 2' lines -> {output: input}."""
    return {int(o): int(i) for i, o in _ROUTE.findall(text or "")}


def parse_on_off(text: str, word: str) -> bool | None:
    match = re.search(rf"{word}\w*\s*[:=]?\s*(on|off|enable|disable)", text or "", re.I)
    if not match:
        return None
    return match.group(1).lower() in ("on", "enable")


def parse_links(text: str) -> tuple[dict[int, bool], dict[int, bool]]:
    """-> ({input: connected}, {output: HDMI or HDBaseT connected})."""
    inputs: dict[int, bool] = {}
    outputs: dict[int, bool] = {}
    for _kind, direction, num, dis in _LINK.findall(text or ""):
        connected = not dis
        if direction.lower() == "input":
            inputs[int(num)] = inputs.get(int(num), False) or connected
        else:
            outputs[int(num)] = outputs.get(int(num), False) or connected
    return inputs, outputs


def parse_stream(text: str) -> bool | None:
    return parse_on_off(text, "stream")


def parse_scaler(text: str) -> int | None:
    t = (text or "").lower()
    if "bypass" in t:
        return 1
    if re.search(r"4k\s*-*\s*>?\s*(to\s*)?1080", t):
        return 2
    if "auto" in t:
        return 3
    return None
