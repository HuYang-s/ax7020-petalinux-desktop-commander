# AX7020 dynamic PL control v2
Validated on the AX7020 running PetaLinux 2023.1 / Linux 6.1.5 and the Desktop Commander systemd service on 2026-12-07.

## Hardware
Vivado 2023.1, xc7z020clg400-2. Reuses the established Zynq PS setup and GP0 / FCLK0. AXI4-Lite register maps remain 0x41200000 (command/response) and 0x41210000 (ID/counter). V1 ID 0x41584931; v2 ID 0x41584932. V2 adds a bench-test output on FPGA W19 (J10 pin 3, LVCMOS33, 4 mA DRIVE setting, SLOW slew). Official pin reference: https://github.com/alinxalinx/AX7020_2023.1/blob/master/RSTdocxs/AX7020UserManual_CN/AX7020UserManual.rst (section 7.4). User previously measured 0 V / 3.3 V on W19 with a different bitstream.

The v2 output is low after reset and command zero. A zero-to-0x504c5332 command transition starts a 300,000,000-cycle pulse (approximately 3 s at 100 MHz); stale trigger does not retrigger. Command zero and reset cancel it. This is an unloaded diagnostic signal, NOT a certified actuator safety controller. The pulse bound assumes healthy FCLK0; no independent hardware cutoff exists.

## Build and package
Run Vivado 2023.1 batch -source build.tcl. Run package.py with the path to Bootgen. In sim/ use xvlog, xelab and xsim with axi_probe.v and tb_axi_probe.v. The testbench shortens the timer for simulation; real board timing is measured separately.

## Board deployment
Keep the existing v1 firmware package at /home/root/pl-control/firmware. Copy this directory's generated firmware package to /home/root/pl-control/firmware-v2 and plctl-v2.py to /home/root/pl-control/. Both hashes are checked before reconfiguration; the shared UIO-only overlay is verified by the v2 manifest. Binary files are generated locally and not committed.

Before any configuration or pulse operation, physically disconnect external PL wiring and actuator power. Do not connect the MOS board or clutch. For unloaded electrical validation only, use a high-impedance multimeter in DC voltage mode or oscilloscope: W19/J10 pin 3 relative to J10 pin 37 ground. Do not short to adjacent supply pins.

From /home/root/pl-control:
    python3 plctl-v2.py status
    python3 plctl-v2.py verify --profile v2
    python3 plctl-v2.py load --profile v2 --confirm-isolated
    python3 plctl-v2.py switch --profile v1 --confirm-isolated
    python3 plctl-v2.py switch --profile v2 --confirm-isolated
    python3 plctl-v2.py selftest
    python3 plctl-v2.py pulse --confirm-isolated
    python3 plctl-v2.py stop

Use load only if the overlay is absent, switch if the known overlay exists. Commands are serialized with the shared local lock; switch rejects unrelated overlays/UIO devices and scans other process file descriptors and mappings before removal. No arbitrary MMIO interface is exposed. Do not run other raw MMIO tools concurrently. The lock does not protect against unrelated privileged programs ignoring it.

## Loader changes and limitations
The first firmware request failed with ENOENT due to a newline in the firmware_class search path. Corrected by writing exact bytes and restoring the original path. The original region overlay added firmware-name to a base DT node and the kernel warned of a leak on removal. The new loader programs through FPGA Manager firmware, then applies an overlay containing only the two UIO child nodes; verifies live region address/size cells (1/1), the actual UIO mappings and hardware ID. Device-tree standalone compilation reports expected address-cell warnings because the base-tree parent is unavailable at compile time; the live DT map was verified. No new firmware-name leak warning appeared during the three switches. Longer-duration stress of reconfiguration, fault injection and resource leak analysis remain pending.

No auto-loading PL boot service is installed. After reboot, check status and load a known image explicitly with isolation confirmed. This avoids automatically activating a pin before safety verification. Unloaded W19 physical voltage was user-verified by multimeter: initial 0 V and approximately 3.3 V during a remotely triggered pulse train. Post-pulse pin voltage was not separately reported; internal automatic off and command clearing passed. Loaded actuator operation and feedback remain unverified.
