# PHD Solutions HDMI matrix for Home Assistant

For the PhD Solutions MXC-4K888-HDT150 8x8 HDBaseT matrix (and others using the same telnet commands).

## What you get

- **A device per output** with:
  - a media player (sources are the inputs; on, off and volume go to the TV over CEC),
  - a press button per input (a tick shows the live one),
  - TV CEC buttons and source CEC buttons (play, pause and so on, sent to whatever input it's watching),
  - output stream switch, scaler select, and screen connected sensor,
  - your custom serial commands.
- **The matrix device**:
  - power on and off,
  - preset buttons,
  - "All outputs" select,
  - panel lock and beep switches,
  - a source connected sensor per input.
- **Live status**: the matrix is checked every 10 seconds, so changes made from its remote or front panel show up.
- **PHD Matrix card**: loads automatically. Add card → PHD Matrix.

## Install

Copy `custom_components/phd_solutions` into your Home Assistant `config/custom_components/` folder and restart. Or add this repository to HACS as a custom repository (type: Integration).

Then go to Settings → Devices & services → Add integration → PHD Solutions. You can scan your network, or enter the IP address. Then name your outputs, inputs and presets, or skip and finish.

## Configure

Under Configure you can:
- rename outputs, inputs and presets,
- add custom serial commands (sent out of an output's HDBaseT receiver RS-232 port),
- remove custom serial commands.

Entity IDs never change when you rename, like `media_player.phd_matrix_output_1` and `button.phd_matrix_output_1_input_2`.

Requires Home Assistant 2024.11 or newer.
