# MUT7 R2 — isolated bench validation

AX7020 / Vivado 2023.1. Experimental firmware snapshot; not the production autoload image. The board was returned to MUT6 after testing.

## Results

- Hardware ID: `0x4d375232`.
- Fixed a Vivado module_ref parameter serialization defect: the original 68-bit mask was represented as a string, enabling only 24 of the intended 62 channels. R2 uses an internal constant. Generated wrapper check passed.
- Routed timing: WNS +0.008 ns, WHS +0.055 ns. Timing margin is small; consult the reports. DRC warnings remain.
- Operator-confirmed isolation: actuator power disconnected and external PL wiring removed. All 62 ordinary channels: high 4000/4000, low 0/4000, PWM 1000/4000 high samples per channel, 100 kHz capture, 1 kHz / 25% commanded duty cycle. CH66 low; W19 actuator output remains interlocked. No external voltage or loaded measurement.
- Global stop, internal protocol regression and 8 MiB cyclic DMA (32 periods, 0 errors) passed. MUT6 restored; 1 MiB DMA loopback 392.758 MB/s, 0 errors.
- Raw capture buffers were not retained in this snapshot. The evidence JSON records the observed counts and capture hashes, not an independent waveform measurement.

## Contents

RTL, XDC and Vivado build inputs; simulation sources; packaging script; tested bitstream, XSA and PetaLinux firmware manifest; implementation reports and board evidence. Packaging script is the original Windows-local build script and references the original repository path; it is not a portable installer. Existing MUT6 DMA ABI/driver was reused.

## Deployment boundary

For physically isolated laboratory validation only. Ordinary channels are not automatically safe if connected to an actuator or other energized equipment. Do not install as an autoload production profile or reconnect powered equipment under this test firmware. W19/CH0 remains hardware-interlocked; independent power cutoff, inactive-state bias, watchdog and prevention of unexpected restart remain necessary. No powered actuator, external communication device, cold boot or production deployment was qualified. The earlier experimental W19 guard-bypass image is not part of this snapshot.
