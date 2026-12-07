**Guarded output API update:** see ../docs/MUT6-PHYSICAL-OUTPUT.md. Install parallelctl-physical.py as parallelctl.py and outputlease.py with the revised driver. Positive physical commissioning pending; keep external interlock.

# MUT6 continuous SG DMA and local output guard

Bench-qualified MUT6: see ../docs/MUT6-ACCEPTANCE.md. Use rebuild-live.tcl, optimize-live.tcl if timing fails, then package.py after verified build-live.log. R2 remains a rollback baseline described in ../docs/MUT5-R2-ACCEPTANCE.md. R2 RTL at f5fe319; R2 revised driver at revisions/mut5-r2/driver. Do not mix ABIs.

Install ringlivectl.py and parallelctl-mut6.py as parallelctl.py beside previous scripts. The MUT6 service file uses multi_ring_live. Physical output arming is not exposed.

    python3 parallelctl.py inventory
    python3 parallelctl.py ring-test --periods 6144 --interval 10
    python3 parallelctl.py ring-recover
    python3 parallelctl.py ring-stream --periods 96 --interval 1000 --save
    python3 parallelctl.py ring-recover

Use ring-recover only when idle and unarmed: normal driver detach/attach and loopback. Do not reconfigure a poisoned DMA. See acceptance record for measured limits and open physical gates.

# MUT5 R2 and MUT6 candidate

MUT5 R2 qualification: see ../docs/MUT5-R2-ACCEPTANCE.md. R2 RTL and original build source are based on commit f5fe319; revised IRQ recovery driver in revisions/mut5-r2/driver. ringctl.py is R2 CLI. Current working RTL and driver are the MUT6 candidate; build with rebuild-live.tcl, optimize-live.tcl if needed, and package.py only after build-live.log records a successful timing-gated build. ringlivectl.py is MUT6 CLI. Do not mix the firmware/driver ABIs.

# MUT5 candidate: hardware scatter-gather ring and local output guard

Status: RTL regressions and target kernel module compilation passed; deployment and routed timing must be separately verified. MUT4 remains the recovery baseline until full MUT5 acceptance. All output arming is disabled in this candidate CLI.

## Architecture
AXI DMA SG enabled, M_AXI_SG joins MM2S/S2MM through HP0. 68 synchronized digital inputs; CH66 (J11 pin 35 / J14) reserved as an input-only external permit. 67 bidirectional pads (4 quarantined channels remain forbidden for physical allocation). PL capture emits 16-byte little-endian frames (32-bit timestamp, three GPIO words). In ring mode control low count=0, TLAST every 16384 frames; one DMAengine cyclic descriptor containing 16 x 256 KiB periods (4 MiB coherent memory). Frame timestamps continuous across periods and descriptor wraps. No userspace physical addresses. Kernel checks callback, hardware sent count, FIFO errors, overwrite margin before/after copy, every frame timestamp, and actual DMA stop/reset. Current qualification session has 9 s software and 10 s hardware limit, not indefinite unattended acquisition. Capture overflow or late consumer is an error, not silently dropped samples.

## Deployment gate
Build Vivado 2023.1 with build.tcl. Run XSim tb_capture_stream, tb_ring, tb_output_guard, tb_parallel, tb_peripheral_core. Build kernel driver against exact PetaLinux kernel artifacts. Package only if routed WNS/WHS >=0, 67 dynamic IOBUF and dedicated input IBUF checked. Verify XSA SG enabled, HP0 and three master segments, control addresses 0x40400000, 0x41220000, 0x41230000. Copy package and ringctl.py to /home/root/pl-control; retain existing stable firmware and dt_context.py. Keep all external devices electrically isolated; detach MUT4 DMA before switching. Do not autoload MUT5 until qualified.
    python3 ringctl.py verify
    python3 parallelctl.py dma-detach
    python3 ringctl.py switch --confirm-isolated
    python3 ringctl.py attach
    python3 ringctl.py guard-status
    python3 ringctl.py test
    python3 ringctl.py capture --frames 4096 --interval 100
    python3 ringctl.py ring-test --periods 32 --interval 1000
    python3 ringctl.py ring-test --periods 64 --interval 100
    python3 ringctl.py ring-test --periods 256 --interval 10
    python3 ringctl.py guard-disarm
    python3 ringctl.py detach
Do not detach or reprogram if poisoned or halt unproven. On safe stop, rollback using ringctl backend (recognizes MUT5) and existing MUT4 verified package. Physical load wiring is not accepted by software tests.

## Independent external protection and electrical test gates
Local guard asynchronously removes output permit on CH66 low and requires fresh zero+arm after fault; 100 ms heartbeat watchdog. This depends on FPGA logic and cannot be the sole emergency stop. A hardwired safety-rated circuit appropriate to actuator hazards must directly remove actuator energy (including inductive transient handling, stored energy and gravity/holding hazards). Normally-closed stop chain, manual reset, appropriately DC-rated switching and auxiliary contact feedback; use an isolated 3.3 V-compatible permit signal to CH66. Never connect a 12 V signal to an FPGA pin; never rely on FPGA high impedance as a safe actuator state. Guard arm not exposed by CLI. Physical acceptance requires wiring, scope and power measurement, independent stop under PS crash/FPGA fault, and verification that power does not automatically return.

Bench only, disconnect actuator power, check actual connector orientation and pin map. J10 pin 3 (CH0 W19) and pin 4 (CH1 W18) are proposed GPIO/UART loopback pair, with series resistor and known input state. Use common GND, 3.3 V logic, verify pin direction and use scope/logic analyzer. I2C requires pullups and a real addressed slave; SPI requires a real 3.3 V slave; RS485 needs compatible transceivers and termination; CAN needs external controller/transceiver and second node; ADC needs reference and calibrated analog source. Do not use internal loopback as electrical acceptance. No external output tests are authorized by simply installing this source.
