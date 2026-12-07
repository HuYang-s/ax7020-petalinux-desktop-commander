# Unified multiprotocol and AXI DMA acceptance — 2026-12-07

## Scope and safety
MUT1 and MUT2 were built and loaded on AX7020-v61 with PetaLinux 2023.1, Linux 6.1.5-xilinx-v2023.1 and Desktop Commander Worker 0.3.8. All external loads remained disconnected; protocol test traffic used explicit virtual loopback and all GPIO plans used physical permit zero. No actual external serial device was driven. 68 expansion channels retained; CH35/37/51/54 are quarantined because they read high in prior and current tests. The shared software registry rejects pin conflicts and quarantined channels; actual hardware arbitration serializes GPIO versus the serial engine. This is not simultaneous operation of separate protocol controllers.

## Host build and simulation
- MUT1 Vivado 2023.1 WNS +0.193 ns, WHS +0.053 ns, 68 explicit IOBUFs with verified nonconstant T controls, bitgen 0 DRC errors. LUT 11139/53200, FF 7694/106400, BRAM/DSP 0. Build elapsed 347.90 s.
- MUT2 Vivado 2023.1 WNS +0.091 ns, WHS +0.047 ns, 68 IOBUFs, 0 DRC errors; 4 DRC warnings and 4 advisories (vendor DMA/interconnect IP: LUT equation terms, unloaded nets, BRAM writefirst advisories). LUT 13279/53200, FF 10591/106400, BRAM 3/140, DSP 0/220. Build elapsed 433.65 s. Timing margin is small; not production timing signoff.
- Both core regressions: 946 GPIO/PWM requests; 75 bus requests including arbitration, duplicate routing, open drain, virtual loopback, abort and hardware timeout. These are RTL simulations, not simulations of the vendor AXI DMA.
- Host and board software tests: 9 device classes, 22 unique pins, rejection of conflicts/invalid/quarantine, atomic registry preservation; SPI compiler modes 0..3, UART/RS485 framing, I2C waveform/NACK, MCP3208 encoding/decoding and MCP2515 software register model.
- MUT2 XSA checked: GP0 DMA 0x40400000..0x4040ffff; MM2S/S2MM both map HP0 0..0x3fffffff (matches live 1 GiB DDR), SG disabled, 32-bit AXIS, IRQ_F2P 0/1 to GIC hardware IRQ 61/62.
- Custom DMA module built from original PetaLinux kernel build artifacts with Module.symvers and ARM GCC 12.2. First compile failed on ATTRIBUTE_GROUPS naming; corrected; CC/MODPOST/LD passed. ELF ARM EABI5; vermagic 6.1.5-xilinx-v2023.1 SMP preempt mod_unload modversions ARMv7 p2v8.

## Board tests
- MUT1 load and MUT2 load: actual FPGA manager operating, two expected UIO mappings, hardware IDs verified.
- SPI 4-mode dry loopback: 64 bytes total; UART and RS485 dry framing 16 bytes each. I2C dry timing 3 NACK slots (no external responder). CAN/ADC dry SPI transport matched bytes; not external CAN frames or ADC conversions. Real I2C ACK, abort/recovery and physical arbitration unverified; external I2C dispatch blocked.
- Actual board registry ephemeral allocation of all 9 device classes, 22 distinct pins; collision and quarantined pin rejected with no mutation; registry-routed SPI mode 3 and GPIO dry task passed, then all test reservations released.
- 68 GPIO/PWM independent dry runs and all-lane simultaneous dry runs passed on both firmware generations; 10,000 echo transactions each, 0 errors. Final MUT2 regression 0.759561175 s.
- XADC IIO actual measured 53.768817 degC, VCCINT 0.990967 V, VCCAUX 1.788574 V, VCCBRAM 0.991699 V, VCCPINT 0.987305 V, VCCPAUX 1.787842 V, VCCODDR 1.486816 V. VREFP/VREFN reported 0; those readings are not validated.
- DMA overlay attached and driver probed; dma1chan0/1 created on 40400000.dma, custom module ready. Actual DDR -> AXI DMA -> AXIS -> AXI DMA -> DDR comparison:
  - 4096 bytes, 70022 ns, 58.496 MB/s, 0 errors.
  - 65536 bytes, 211291 ns, 310.169 MB/s, 0 errors.
  - 1048576 bytes, 2664418 ns, 393.548 MB/s, 0 errors.
  - Actual fabric IRQ 61 and 62 each counted 3 after 3 tests.
  - 20 additional 1 MiB transfers, 20971520 bytes, all 0 errors; mean 393.906 MB/s, min 392.823, max 394.397. Invalid length 4097 rejected. Payload round-trip completion rate only; excludes pattern generation/check and AI network time.
- DMA detach passed; initial overlay with -@ generated kernel warning about exported /__symbols__/axidma. Rebuilt DTBO without symbol export (local/external fixups retained), corrected host and board script; reattach, 1 MiB repeat 2662884 ns / 393.775 MB/s / 0 errors, detach passed and no new symbol leak warning. Standalone DTC base-cell warnings persist, actual live cells/maps verified. Out-of-tree kernel module taint is expected.
- MUT2 -> MUT1 -> MUT2 live rollback/reload completed; bus and all 68 GPIO/PWM regression passed. Boot ID unchanged, Worker PID 476, NRestarts=0, active. All logical/running/physical-drive/staging/permit masks zero. DMA client/module and dedicated DMA overlay detached, ready to attach on demand. Registry empty. Rootfs 5.1G, 116.6M used, 4.8G available. No boot files changed.

## Source artifact digests
MUT1 firmware f4dfc529b6d668b11372a688f8bd3bb25e65b5c14c7eb3b84d666a01c92b50aa
MUT2 firmware ae6a65f875c3723928196af70f682ae84e3f5e9365b1d6abfaa3b9777272d68c
DMA overlay source 8804e15cbe7009171bbf8aed97c90002afcbf1311a7c7d7ad2905392ef01ca32
DMA module 9bca00ef8de3970844b09e687fc4f58937aaa759fa29edaf327449ed98414fa2
Unified multictl.py (final board version) 1f984f11e1c337fede49feeb272f053f2e6974738c94784771ae79456c113f70
dmactl.py (symbol fix) 5d29d27e62d85fc4b155b142cc9e6236ee74078fbfc90bcaf0571d41c21c214c
protocols.py f95d891f0d668464934c45800f20cdb14602b9743e7a4fc1ca379307360329e4

## Remaining gates
The physical interface tests for UART, SPI, I2C, RS485, CAN, external ADC and all 68 GPIO/PWM pins are not complete. CAN controller loopback adapter requires real MCP2515 and safe transceiver; no normal-mode CAN network transmission. I2C needs early NACK abort/recovery and external bus verification. UART RX is bounded single-byte, not streaming. RS485 needs transceiver, bias/termination and scope. External ADC needs actual chip/reference/calibration. DMA proven as internal bounded loopback, not continuous external acquisition; no zero-copy user data API. Independent hardware cutoff, long-term reliability, boot-time PL autoload and clean production build signoff remain open. The original PetaLinux image was not rebuilt during this extension.
