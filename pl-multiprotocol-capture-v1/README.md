# MUT4 hardware timestamped digital capture

MUT4 integrates the four-engine MUT3 core, a 128-frame FIFO and AXI-Stream capture mux at 0x41220000 (control/status). DMA at 0x40400000 uses GP0 for configuration and HP0 for DDR. At 100 MHz PL clock, each 16-byte little-endian frame contains uint32 timestamp (clock cycles since start), GPIO[31:0], GPIO[63:32], GPIO[67:64] (upper 28 bits zero). Interval 8..32767 cycles, 1..65535 frames; kernel limits count*interval to 50 million cycles. The hardware detects FIFO overflow and timeout. The kernel rejects any overflow, missing completion, timestamp gap or wrong frame size. Idle capture mux passes normal DMA loopback. Capture is finite burst, not gapless continuous acquisition across blocks, and it is digital, not analog ADC.

Build with Vivado 2023.1 using build.tcl, compile capture_stream.v/tb_capture_stream.v with XSim. Build driver against actual PetaLinux kernel build artifacts (Module.symvers and ARM cross compiler), e.g. make -C <kernel-build-artifacts> M=<absolute driver dir> ARCH=arm CROSS_COMPILE=<toolchain prefix> modules. Copy ax7020_dma_capture.ko to firmware/, package.py with Bootgen. Dedicated device tree overlay is applied only while MUT4 active; dynamic module must detach before switching. No arbitrary user-supplied DMA addresses. User API in ../pl-multiprotocol-parallel-v1/parallelctl.py and dma4ctl.py.

    python3 parallelctl.py dma-attach
    python3 parallelctl.py dma-capture --samples 65535 --interval 10 --save
    python3 parallelctl.py dma-detach

With attached DMA, batch supports --capture-samples and --capture-interval. 10 MHz capture and four serial engines plus GPIO were verified concurrent in actual hardware. Saved binary file is local to board captures/; parse with struct.iter_unpack('<IIII', raw). A single block contains up to 1,048,560 bytes. External waveform stimulus, long-duration gapless ring DMA, external ADC and production safety remain separate requirements. See acceptance report for actual measured data.
