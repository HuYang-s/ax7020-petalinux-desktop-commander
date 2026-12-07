# PL control proof of concept
This is a diagnostic PL design with no external PL output pins. It uses the existing PS DDR/MIO configuration, M_AXI_GP0, 100 MHz FCLK0, two AXI GPIO IPs and internal Verilog loopback logic. It is not an actuator controller.

## Build
Run Vivado 2023.1 in batch with build.tcl. Convert with Bootgen 2023.1:
`bootgen -image bitstream.bif -arch zynq -process_bitstream bin -w on`.
Build output in this run: WNS +4.300 ns, WHS +0.026 ns, DRC 0 errors, LUT 748, FF 1641, no BRAM/DSP. Do not infer hardware test from these results.

## Deployment
Copy plctl.py and firmware/ to /home/root/pl-control. Firmware manifest contains hashes of the binary and DTS. The loader uses Linux FPGA Region / configfs device-tree overlay and fixed UIO mappings; it does not modify boot files or disable the service's filesystem protection. Existing DT has fpga-full and fclk-enable=1. Do not access PL MMIO before successful load and exact map checks.

Before reprogramming the complete PL, physically disconnect all actuator power and external PL wiring, including MOS module / clutch; I/O can change during reconfiguration. Do not use a motor or clutch as a first test. No automatic PL loading at boot is installed in this stage. Inspect other overlays before replacing; never remove another device's overlay.

`python3 plctl.py status` and `python3 plctl.py verify` are non-actuating checks. After physical isolation is confirmed, `python3 plctl.py load --confirm-isolated` loads firmware and creates named UIO devices; `python3 plctl.py selftest` validates firmware ID, advancing counter, and 37 patterns. If load or MMIO fails, stop; use local console recovery and investigate clocks/reset/overlay. No arbitrary register or pin write API is exposed.

Physical I/O is a separate, pin-verified hardware extension requiring default-safe outputs, bounded pulses/watchdog and electrical testing. The actual FPGA Manager load, UIO binding and physical I/O remain unverified until real board tests.
