# MUT3/MUT4 concurrent peripheral platform

MUT3 has four independent programmable serial engines, 68 GPIO/PWM channels and AXI DMA loopback. MUT4 retains these features and adds hardware timestamped 68-bit digital input capture through AXI DMA. Both were built in Vivado 2023.1 and tested on AX7020/PetaLinux. See docs/MUT3-MUT4-ACCEPTANCE.md for measured results and limitations.

## Protocol and safety
The PER2 GPIO mailbox is retained. Serial operations 12..15 use channel bits [6:5] as engine number and [4:0] as local role/control. Op14/ch5 commits a four-bit engine mask atomically; ch6 reads busy mask. Engine route reservations reject overlap with any running GPIO or other engine. GPIO and independent serial routes may run together. Each engine has its own 512-word program and sample RAM, 100 ms hardware budget, and independent stop. Raw zero clears all. Channel 35/37/51/54 are quarantined in hardware for physical drive and software allocation.
Tagged upload (op13 local ch1) checks I2C ACK at the marked sample, NACK causes bounded STOP recovery; ch2 detects transmitted-one arbitration loss and releases without STOP. Recovery failure and arbitration loss are distinct result codes. Explicit nine-clock bus-clear is supported. These mechanisms were simulated and dry-run tested; real external I2C arbitration/ACK/electrical timing remains unverified.
Physical outputs default disabled. Registry allocations and batch tasks default dry-run; any drive:true requires --physical --confirm-wiring, and external I2C requires --single-master. Never attach a differential bus or 5 V logic directly. External pull-ups, level shifting, transceivers, independent cutoff and proper bias/termination are required. The root Worker remains privileged; ownership assumes trusted clients use the shared lock.

## Build and board deployment
Build.tcl targets XC7Z020CLG400-2 and gates timing, 68 IOBUFs and nonconstant T control. Run XSim for tb_parallel and tb_peripheral_core including bus_engine.v. For host Python tests add ../pl-multiprotocol-v1 to PYTHONPATH (multictl.py and protocols.py dependencies). Copy the previously built matching ax7020_dma_loopback.ko to firmware/ before packaging MUT3. Run package.py with Bootgen path. Install firmware-multi-parallel and firmware-multi-capture (MUT4 separate project) and parallelctl.py, dma3ctl.py, dma4ctl.py in /home/root/pl-control. Existing plctl-v2.py, periphctl-v2.py, multictl.py and protocols.py are required. No generated binaries committed.

    python3 parallelctl.py status
    python3 parallelctl.py selftest
    python3 parallelctl.py gpio-selftest
    python3 parallelctl.py allocate --device uart_demo --protocol uart
    python3 parallelctl.py allocate --device spi_demo --protocol spi
    python3 parallelctl.py allocate --device i2c_demo --protocol i2c
    python3 parallelctl.py allocate --device rs485_demo --protocol rs485
    python3 parallelctl.py allocate --device pwm_demo --protocol pwm
    python3 parallelctl.py batch --plan example-batch.json
    python3 parallelctl.py dma-attach
    python3 parallelctl.py batch --plan example-batch.json --capture-samples 16384 --capture-interval 10
    python3 parallelctl.py dma-detach
    python3 parallelctl.py stop

The combined batch prevalidates the DMA client before starting engines and reports actual overlap snapshots; short tasks can finish before capture, so check result. Capture is MUT4-only. All example tasks are dry-run. Release registrations when finished. Single transfer uses existing SPI/UART/RS485/ADC/CAN adapter APIs; CAN is MCP2515 controller loopback only, UART RX single byte, external analog ADC not verified.

## Boot
The installed root-owned unit is /home/root/pl-control/ax7020-pl-autoload.service, linked and enabled through systemctl. Marker .autoload-enabled in that directory is the bench opt-in. Default MUT4. Boot-init verifies manifest, refuses unrelated overlays or unexpected active profile, loads only if no expected overlay, checks all output and engine masks zero. No DMA auto-attach or output activation. Systemd no-overlay reload was tested without a reboot; physical cold boot remains a separate gate. Disable autoload with systemctl disable ax7020-pl-autoload.service and remove the marker when connecting external devices unless their independent output inhibit is verified. No protection settings were changed.
