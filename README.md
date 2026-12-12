# PHD Solutions HDMI matrix for Home Assistant

Controls a PHD Solutions HDMI matrix over telnet (port 23 by default).

- Each output is a media player. Its sources are the inputs.
- Each output is its own device holding its media player and a press button per input.
- The matrix device holds Power on and Power off.
- The button for an output's current input shows a tick.
- Network scan during setup to find the matrix.
- Name inputs and outputs under Configure.

## Install

Copy `custom_components/phd_solutions` into your Home Assistant `config/custom_components/` folder, restart, then go to Settings → Devices & services → Add integration → PHD Solutions.

Or add this repository to HACS as a custom repository (type: Integration).

## Dashboard

`dashboard.yaml` is a ready-made dashboard for a 4x4 matrix. Create a new dashboard, open the Raw configuration editor and paste it in.

Requires Home Assistant 2024.11 or newer.
