# MUT1/MUT2 unified AX7020 peripheral management

The MUT1 hardware profile keeps all 68 expansion IOBUFs, the PER2 GPIO/PWM core, and adds a programmable PL serial transaction engine. MUT2 adds an AXI DMA DDR/AXI-Stream loopback. See ../docs/MULTIPROTOCOL-ACCEPTANCE.md for actual test scope. The current platform is a bench-development baseline, not an industrial safety controller.

## Architecture
- FPGA Manager + two named UIO devices at 0x41200000 and 0x41210000, with validated maps, aligned 32-bit mailbox and hardware ID MUT1=0x4d555431 / MUT2=0x4d555432.
- 68 configurable expansion signals. All physical outputs default high impedance with weak pull-down. The 68 GPIO/PWM channels and the serial engine are mutually exclusive while running; one serial engine executes one transaction at a time. This is dynamic routing, not simultaneous independent UART/SPI/I2C controllers.
- Persistent atomic JSON registry: 9 logical device classes, exclusive pin allocation, automatic or explicit role assignment, shared process lock; no reuse until release. The 4 observed-high J11 channels 35,37,51,54 are quarantined, even for auto allocation. The remaining 64 channels are allocatable; verify real electrical wiring before use. No automatic physical drive.
- Serial engine: 512 instructions, 512 4-bit sample slots, configurable divider; each instruction holds a 4-role drive/value vector for 1..1023 ticks, optionally waits for input condition or samples pins. A 100 ms hardware budget bounds the transaction. Explicit virtual loopback mode is used for dry tests; external mode routes actual synchronized pins. Clock-dependent timeout is not an independent failsafe.
- I2C hardware enforces open drain for roles 0/1. Current waveform compiler supports basic 7-bit start/stop/repeated-start and clock stretch wait, with ACK capture. External I2C dispatch is deliberately blocked until early NACK abort/recovery, arbitration and electrical validation are implemented. No real I2C ACK claimed.
- UART 8N1 TX up to 48 bytes and single-byte external RX; SPI modes 0..3 up to 31 bytes, 1 kHz..2 MHz configured range. RS485 uses UART with DE control (external transceiver, fail-safe bias and termination required). No uninterrupted RX, multi-master I2C, CAN bus normal-mode or streaming ADC claim.
- MCP2515 classical CAN adapter supports isolated controller loopback via SPI; tested with software register model and PL SPI transport, not a real controller. MCP3208 12-bit ADC adapter tested for encoding/decoding and PL SPI transport; no actual external conversion. Use 3.3 V-compatible circuits, never directly attach differential bus or 5 V logic.
- PS XADC IIO reads actual on-chip rails and temperature; raw VREF channels may be zero/unavailable. No generic arbitrary analog voltage input via GPIO.
- MUT2 DMA uses Linux DMAengine, not userspace physical addresses. DMA test uses kernel-owned coherent buffers only; separate overlay and kernel client must be detached before reprogramming. See ../pl-multiprotocol-dma-v1/README.md.

## Build / deploy
Vivado 2023.1 batch -source build.tcl -log build-safe.log. Top-level IOBUF count=68 and nonconstant T drivers are checked before bitgen. Run package.py with Bootgen path, test_protocols.py, and the two XSim testbenches (include bus_engine.v). Keep existing verified firmware profiles and scripts. Copy firmware to /home/root/pl-control/firmware-multi, and multictl.py/protocols.py to /home/root/pl-control. The updated CLI also supports MUT2 if its firmware and dmactl.py are installed.

Keep external devices disconnected while reconfiguring. Use the shared lock and do not run other raw MMIO clients concurrently. The root Worker remains privileged; software ownership is cooperative with trusted privileged clients. Do not autoload any output on boot.

    python3 multictl.py inventory
    python3 multictl.py switch --profile multi --confirm-isolated
    python3 multictl.py selftest
    python3 multictl.py allocate --device spi_demo --protocol spi
    python3 multictl.py transfer --device spi_demo --data 123456 --rate 250000 --mode 3
    python3 multictl.py list
    python3 multictl.py release --device spi_demo
    python3 multictl.py xadc
    python3 multictl.py stop

Explicit role pins are comma-separated channel IDs in the role order shown by the registry schema, e.g. spi=sck,mosi,miso,cs. The normal transfer is dry-run. Physical output requires explicit --physical --confirm-wiring and a verified external circuit; no physical test is performed by selftest. The I2C external path is blocked. The CAN adapter only uses MCP2515 controller loopback. No independent emergency stop or continuous actuator mode.
