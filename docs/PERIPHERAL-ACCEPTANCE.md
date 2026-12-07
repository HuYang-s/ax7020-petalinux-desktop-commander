# PER1 multichannel platform acceptance - 2026-12-07

## Scope
AX7020 / PetaLinux 2023.1 / Worker 0.3.8. Existing AXI1/AXI2 profiles retained. Eight fixed input pins and eight independently configurable digital/PWM outputs on J10; all external loads remained disconnected. Firmware ID PER1 (0x50455231). Physical pin-level electrical measurements of this new profile are not yet performed.

## Actual host-side tests
- Vivado 2023.1, xc7z020clg400-2, synthesis, route, bitstream and XSA export: PASS, elapsed 225.44 s.
- WNS +2.878 ns, WHS +0.053 ns, bitgen DRC errors 0.
- LUT 1688 / 53200, FF 2361 / 106400, BRAM 0 / 140, DSP 0 / 220.
- XSim: PERIPHERAL_RTL_PASS commands=369 pwm_high=25/100 lanes=8. Includes independent/simultaneous lanes, input synchronization, PWM, parameter rejection, busy rejection, reset, timeout, stale command and stop.
- Host schema test: valid=1, invalid=18, PASS.
- Firmware SHA256 e29e4a17f390833299ac66fee2c472b8f01811f8456045a12096b620fc37db1f
- DTS SHA256 3a8362b8033b8a0dfe4de103358f074814dd700be00ea2390376073db718cf08

## Actual AX7020 tests
- Firmware transferred and verified; runtime switch from v2 to periph PASS. Initial all masks zero.
- First selftest failed with acknowledgement timeout on the second request. Reproduced with struct.pack_into: sequence-zero request returned zero even though final GPIO command register matched. Aligned ctypes.c_uint32 access correctly acknowledged both sequence values. Controller fixed on board and host, SHA256 339dd2dc30cb7b776974747f919cbe4878aa03e4c1b68e1713c42323f2d65561.
- 10000 random 24-bit echo/ack transactions, 0 errors, 0.7507562 s (application-level, not AXI bandwidth).
- Eight independent digital lanes, start/stop, busy rejection PASS. 8_CHANNEL_INDEPENDENT_PASS.
- All eight digital lanes simultaneous start: mask=255, initially output=255/running=255, varying durations 100..240 ms, finished at 0.240519 s, final output=running=0.
- All eight PWM lanes simultaneous start: mask=255, independently configured period/high times, duration 150 ms, finished at 0.150615 s, final output=running=0. Physical PWM waveform not measured.
- Mixed JSON plan (CH0 digital, CH1 PWM, CH2 PWM): mask=7, observed=7, finished at 1.200972 s, final masks zero.
- PERIPH_SELFTEST_PASS and GLOBAL_STOP_PASS.
- Client-exit test: 8 outputs internally high with 1000 ms hardware leases; client deliberately exited without clearing command; separate client after 2 s verified output=running=0. HARDWARE_LEASE_AFTER_CLIENT_EXIT_PASS. This does not test a stalled PL clock or independent cutoff.
- PER1 -> AXI2 -> PER1 online rollback/reload: PASS; AXI2 37/37 loopback; final PER1 input/output/running masks zero.
- FPGA Manager operating, overlay applied, two UIO devices. Boot ID unchanged; Worker PID 476, NRestarts=0, active. No system reboot or Worker restart.
- DTC standalone address-cell warnings remain, because the base tree is absent at compilation; loader verifies live region cells and actual UIO maps. Temporary LAN file server terminated.

## Remaining gates
Physical electrical verification of all eight outputs and inputs, loaded hardware/actuator tests, oscilloscope PWM and timing measurements, actual sensor feedback, independent hardware cutoff, long-duration reliability and power-on auto-configuration. UART/SPI/I2C/CAN/RS485/ADC are future profile extensions, not implemented or validated here. No automatic output activation or automatic PL load at boot.
