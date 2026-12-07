# AX7020 PL-control v1 validation (2026-12-07)

## Actual executed tests

| Check | Result |
|---|---|
| ChatGPT via AX7020-PetaLinux MCP, hostname ax7020-v61, root, armv7l | PASS |
| Worker service active | PASS |
| Kernel FPGA Manager, FPGA Region, configfs and UIO driver | Present |
| Device tree fpga-full, 1 address/size cell, fclk-enable=1 | Verified |
| Vivado 2023.1 synthesis, implementation, routing, bitstream and XSA export | PASS |
| WNS / WHS | +4.300 ns / +0.026 ns |
| Bitstream generation DRC errors | 0 |
| LUT / FF | 748 / 1641 |
| BRAM / DSP | 0 / 0 |
| XSim RTL-only selftest | PASS, 37 patterns, reset and advancing counter |
| Bootgen Zynq PCAP conversion | PASS, 4045568 bytes |
| LAN transfer to AX7020 and firmware manifest verification | PASS |
| Board-side DTC compilation and decompilation | PASS |
| Board-side Python syntax and safe-status commands | PASS |
| Load without physical isolation confirmation | Rejected (return 1), no overlay/FPGA state change |
| Existing Worker after staging | active |

Firmware SHA256: 05c1cb8718b5e74b0c8c97ea666a00420ddc6c62349894c89933a169feef03bf
DTS SHA256: eb6414be3259bcf7169b32cde09fd25573a908c3e6cb1cb67fbe6c0f67c2065f
DTBO SHA256: 267fa27f63ef1464a7ee5359c6e35528a3cb3e36975731e7ded9799e557f0ba6
Board controller SHA256: 00b9007c2c335581e9ce902a101d297c66482e10b20157d3c455fd9cd2349fc3

Firmware and controller staged on board in /home/root/pl-control. Temporary LAN transfer server stopped. Current FPGA manager state unknown, overlay absent, UIO devices absent. No FPGA programming or MMIO performed.

## Pending real-hardware gates

1. Physically isolate external actuators and PL wiring, then program the diagnostic firmware using FPGA Region and configfs.
2. Confirm FPGA state, overlay, exact UIO map, ID, counter and 37 pattern MMIO test.
3. Validate controlled repeat loading/reconfiguration and recovery; then integrate service with the approved firmware catalog.
4. Add pin-verified, fail-safe physical I/O design and electrical tests; do not drive the existing MOS/clutch until power and wiring have been verified.

This snapshot is a build- and staging-validated candidate, not a completed live PS/PL or actuator acceptance. Original boot files and root filesystem service baseline were not changed.
