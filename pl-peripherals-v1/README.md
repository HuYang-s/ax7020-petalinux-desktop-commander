# AX7020 standard peripheral platform (PER1)
This profile extends the previously tested PetaLinux / UIO / FPGA Manager platform. It uses eight fixed-direction 3.3 V digital inputs and eight independently configurable digital/PWM outputs. It is a bench interface, not a safety-certified motor, clutch or power controller.

## Hardware
Vivado 2023.1, XC7Z020CLG400-2; PS configuration copied from the tested AXI2 project. FCLK0 nominally 100 MHz. Two AXI GPIO blocks reuse existing UIO maps (0x41200000 command/response, 0x41210000 ID/counter). Hardware ID 0x50455231 (PER1).
Pin mapping (J10): output CH0..7 = pins 3,5,7,9,11,13,15,17; input CH0..7 = pins 4,6,8,10,12,14,16,18. The corresponding package pins are in pins.xdc. Reference: ALINX AX7020 2023.1 user manual section 7.4: https://github.com/alinxalinx/AX7020_2023.1/blob/master/RSTdocxs/AX7020UserManual_CN/AX7020UserManual.rst. Verify the board revision, header orientation, bank voltage and actual electrical signals before connecting any external electronics.

All outputs are low on reset, disabled until configured, limited to a single 1-3000 ms activation and stopped by a raw zero command. Each channel has independent mode, period, high time and duration. Digital or PWM mode can be configured without a bitstream change. PWM period 20-20000 us (50 Hz-50 kHz), duty high time 0..period in 1 us steps. Eight inputs are sampled using two-stage synchronizers with weak pull-down constraints; there is no debounce or analog measurement. Hardware timer assumes healthy FCLK0; an independent hardware cutoff is required for hazardous actuators. No continuous mode, no automatic rearm, no automatic PL startup.

## Register protocol (ABI 1)
Command word at 0x41200000: sequence bit 31, opcode [30:27], channel [26:24], payload [23:0]. A change in sequence executes exactly one command. Reply at 0x41200008: sequence bit 31, status [30:28] (0 OK, 1 invalid, 2 busy, 3 unconfigured), opcode [27:24], result [23:0]. Raw word zero clears all running outputs and resets sequence/response to zero. Acknowledgement must match sequence and opcode. Only one client may issue commands at a time; use the shared file lock in periphctl.py.
- 1: set mode 0=off, 1=digital, 2=PWM.
- 2: set PWM period in us.
- 3: set PWM high time in us.
- 4: set activation duration in ms.
- 5: start channel bitmask atomically, rejecting active or invalid channels.
- 6: stop selected channel bitmask.
- 7: return [23:16] synchronized inputs, [15:8] internal output state, [7:0] running state.
- 8: read configuration field selector 0 mode, 1 period, 2 high time, 3 duration.
- 9: echo payload XOR 0x5ac39e (diagnostic).
Configuration changes while a channel is running are rejected. Registers 0x41210000 and 0x41210008 report the ID and free-running clock counter. Internal output state does not establish physical pin voltage.

## Build / simulation
Run Vivado batch -source build.tcl. Use xvlog/xelab/xsim with peripheral_core.v and tb_peripheral_core.v. The testbench accelerates the timer. Run package.py with the Bootgen executable path. Python test_schema.py validates the JSON schema without MMIO. Generated binaries and temporary transfer files are excluded from source control.

## Deployment
Keep both previous firmware profiles and the validated plctl-v2.py at /home/root/pl-control. Copy the generated firmware directory to /home/root/pl-control/firmware-periph and periphctl.py to /home/root/pl-control/. Use periphctl.py (not the old controller) for switching among all three profiles. It reuses the v2 loader, UIO-only overlay, exact map/ID checks, SHA256 validation and shared lock. Hash manifests detect corruption, not malicious replacement by an already privileged user.

Keep all external loads disconnected. With physical isolation confirmed:
    python3 periphctl.py describe
    python3 periphctl.py verify
    python3 periphctl.py status
    python3 periphctl.py switch --profile periph --confirm-isolated
    python3 periphctl.py selftest --confirm-isolated
    python3 periphctl.py run --plan example-plan.json --confirm-isolated
    python3 periphctl.py stop
    python3 periphctl.py switch --profile v2 --confirm-isolated
Use load instead of switch when no overlay exists. Do not operate other MMIO clients concurrently. Run uses a versioned JSON plan, validates every parameter, reads back configuration, starts selected lanes atomically, polls internal status, and clears on exit. A hardware lease independently expires even if the userspace process dies, provided PL clock remains running. No raw arbitrary-address write API is exposed by this controller. The root-level Worker itself remains privileged.

## Scope
Digital and PWM logic only. UART/SPI/I2C/CAN/RS485/ADC and real sensor/actuator electrical validation are separate extensions; external transceivers/level shifting and independent protection are required. No certification or production release is implied.

## Actual validation
See ../docs/PERIPHERAL-ACCEPTANCE.md. The ARMv7 mailbox uses aligned 32-bit ctypes MMIO; do not substitute byte-oriented packing writes for this command protocol. The new profile is currently staged and tested on the board.
