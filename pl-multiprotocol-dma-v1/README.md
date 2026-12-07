# MUT2 AXI DMA extension

MUT2 extends the validated MUT1 design with an AXI DMA v7.1 simple-mode MM2S/S2MM pair. GP0 controls the DMA at 0x40400000, both DMA memory masters share PS HP0 via AXI interconnect, direct 32-bit AXI-Stream loopback, FCLK0 nominal 100 MHz, two fabric interrupts via IRQ_F2P[1:0]. No external pins required for DMA. Existing 68 GPIO and serial engine remain available.

## Build
Use Vivado 2023.1 batch -source build.tcl -log build-safe.log, then build the kernel module against the actual matching kernel build artifacts, not a generic Linux header package. For the original PetaLinux project: kernel build artifacts under build/tmp/work-shared/zynq-generic-7z020/kernel-build-artifacts, ARM GCC 12.2 from Yocto recipe-sysroot-native. Use make -C <kernel-build-artifacts> M=<absolute driver directory> ARCH=arm CROSS_COMPILE=<absolute ARM toolchain prefix> modules. Copy ax7020_dma_loopback.ko to firmware/. Run package.py with Bootgen path; it hashes both firmware and the DMA overlay/module. No binary build artifacts are committed. The GPL-2.0 module has no arbitrary memory access API.

## Deployment
Use existing verified /home/root/pl-control firmware and updated multictl.py from ../pl-multiprotocol-v1. Copy firmware/ to firmware-multi-dma and dmactl.py to board control directory. Keep all external devices isolated. Do not program unless the hardware timing and IOBUF gates passed. Verify device-tree clock and IRQ mapping from XSA. Attach only when MUT2 ID is verified, overlay clean, hashes match and Xilinx DMA driver bound.

    python3 multictl.py switch --profile multi_dma --confirm-isolated
    python3 multictl.py selftest
    python3 multictl.py dma-attach
    python3 multictl.py dma-status
    python3 multictl.py dma-test --size 4096
    python3 multictl.py dma-test --size 65536
    python3 multictl.py dma-test --size 1048576
    python3 multictl.py dma-detach

The client allocates two 1 MiB coherent DMA buffers, generates deterministic pattern in kernel, submits RX then TX, waits for both completions and checks every returned byte. Size 4 KiB..1 MiB, multiple of four. On failure it terminates DMA; if termination fails it is poisoned and normal module unload is prevented. Do not manually remove overlay or reconfigure poisoned/unknown DMA state. Successful detach releases channels and removes only the dedicated DMA overlay. The general loader refuses reconfiguration while unrelated overlay exists. No unattended boot load. This is internal DMA transport, not a production continuous acquisition pipeline.
