# PER2: 68-channel runtime-configurable FPGA IO platform

This profile uses all 34 signal pins of J10 and all 34 signal pins of J11 of the ALINX AX7020. Pins 1,2,37..40 are supply/ground and excluded. Channel 0..33 maps to J10 pins 3..36; channel 34..67 maps to J11 pins 3..36. See pinmap.json and pins.xdc. Source: ALINX AX7020_2023.1 user manual sections 7.4/7.5, https://github.com/alinxalinx/AX7020_2023.1/blob/master/RSTdocxs/AX7020UserManual_CN/AX7020UserManual.rst. Board revision and bank voltage must be verified before external drive; J10 crosses banks 34 and 35, J11 uses bank 35. Default 3.3 V LVCMOS, weak pull-down, DRIVE=4, SLOW. These are logic signals, not power outputs.

## Capabilities and constraints
Each pin can be sampled (two-stage synchronized digital input) or configured independently for a bounded digital/PWM task. All pins are tri-stated unless a physical-drive permit is explicitly staged and the task is active. The weak internal pull-down is not a safety-rated output clamp. Period 20..20000 us, high time 0..period, 1 us resolution, nominal FCLK0 100 MHz. Duration 1..3000 ms. Outputs return to high impedance at timeout or stop, not necessarily to a driven-low voltage. The clock must remain healthy. External actuator circuits require independent bias, cutoff, isolation and interlocks. Do not connect a camera, expansion board, or external load while reconfiguring. All 68 pins are not guaranteed to drive arbitrary loads concurrently; validate bank current, SSO and electrical requirements separately.

PER2 hardware ID 0x50455232. Two previously validated UIO mappings: 0x41200000 command, +8 response; 0x41210000 ID, +8 counter. ABI 2 request: bit31 sequence, [30:27] opcode, [26:20] channel/group, [19:0] payload. Response: bit31 sequence, [30:28] status, [27:24] opcode, [23:0] data. Single serialized writer, aligned 32-bit ctypes MMIO; raw zero global stop clears permits and staging. Group 0..3 has 16 channels each; group 4 has channels 64..67 only.
- 1 mode: 0 input/off, 1 digital, 2 PWM; 2 period us; 3 high us; 4 duration ms. Configuration is rejected for running lanes, and changes clear the lane's output permit.
- 5 set staged selection mask for group; 6 commit all staged lanes atomically; 7 stop selected group lanes; 8 read group field (0 input,1 logical output,2 running,3 physical output enable,4 staged,5 permit).
- 9 read per-channel config (0 mode,1 period,2 high,3 duration); 10 echo XOR 0xac39e; 11 stage explicit drive mask for group (must be subset of staged lanes). Invalid groups, channels, values, busy and unconfigured commands are rejected.
- Input and output masks read group by group are not an atomic snapshot. Very short tasks may complete before Linux observes their running state. Hardware ID/readback does not independently establish pin-level waveform.

## Build
Vivado 2023.1 batch -source build.tcl -log build-safe.log; part xc7z020clg400-2. RTL sim: xvlog peripheral_core.v tb_peripheral_core.v; xelab tb_peripheral_core -s tb_per2; xsim tb_per2 -runall. Testbench accelerates the timer. Package with python package.py <bootgen executable>. Generated binary files excluded from git. Top-level per2_top.v explicitly instantiates 68 IOBUFs; build script verifies all 68 and rejects constant T drivers before bitgen. The initial inferred-tristate build generated 68 critical warnings (Synth 8-5799) and was quarantined, not deployed. package.py rejects a missing safe-build gate.

## Deployment
Preserve old firmware and plctl-v2.py in /home/root/pl-control. Copy firmware package to firmware-per2, periphctl-v2.py to root, pinmap.json as pinmap-per2.json. Use this controller for all four profiles (v1, v2, periph, per2). Before any bitstream change physically disconnect J10/J11 external loads and actuator power; do not reconfigure an attached camera or expansion module. Load/switch explicitly with isolation flag; never autoload physical output on boot. Existing UIO-only overlay and hash checks reused. This is not partial reconfiguration (whole PL image changes).

    python3 periphctl-v2.py describe
    python3 periphctl-v2.py verify
    python3 periphctl-v2.py status
    python3 periphctl-v2.py switch --profile per2 --confirm-isolated
    python3 periphctl-v2.py selftest
    python3 periphctl-v2.py run --plan example-plan-v2.json
    python3 periphctl-v2.py stop
    python3 periphctl-v2.py switch --profile periph --confirm-isolated

The default JSON plan is dry-run (logical outputs and running state, no driven pins). Only entries marked drive:true can obtain physical drive permission, and the CLI rejects these without --confirm-isolated. Do not use physical drive until the selected pin and wiring are verified. No general arbitrary register API. Keep the root Worker trusted and use no concurrent raw MMIO clients.

## Remaining extension
UART/SPI/I2C/CAN/RS485/ADC require distinct logic, pin ownership and where applicable transceivers/ADC circuitry. They are not included in this profile. Do not claim loaded physical-device control or certification from RTL and internal dry-run tests.

## Actual validation
See ../docs/PER2-ACCEPTANCE.md for the corrected 68-IOBUF build, 10000 AXI transactions and all 68 logical channels tested on the actual board with physical drive disabled. Four J11 input pins read high and need electrical verification before use.
