# MUT4 maintenance and reconfiguration stress — 2026-12-07

Actual AX7020-v61/PetaLinux 2023.1 results:
- Corrected inventory to derive profile and ID from hardware (multi_capture, 0x4d555434); report PL DMA separately from PS DMA.
- Re-enabled PL DMA registration and verified systemd safe boot-init with attached DMA. The service was restarted, not the Worker. Cold power-cycle not tested here.
- DTC compilation explicitly checks live parent address/size cells; a temporary compile context is stripped before applying. No global exported symbols or existing parent-property changes. DMA node ranges added. Old firmware-name and exported symbol warnings remain historical.
- 30 DMA-only attach/test/detach cycles passed, followed by 100 full PL reconfigurations + UIO + DMA attach/4 KiB loopback/detach. Used persistent kernel journal rather than dmesg equality. Zero new overlay warnings. Final DMA reattach, 1 MiB 393.131 MB/s, errors=0.
- 100-cycle memory KiB: SUnreclaim 6292 -> 6612, MemAvailable 909612 -> 906756, CmaFree 2504 -> 2316. No monotonic large growth after warm-up; this does not prove no memory leak. No kmemleak instrumentation or long-duration burn-in.
- Real Vivado 2023.1 MUT4 report bundle delivered to board reports/multi_capture; report and firmware SHA256 verified. LUT 17584/53200, FF 12713/106400, BRAM 3/140, DSP 0/220, WNS +0.201 ns, WHS +0.044 ns. Power estimate 1.871 W, confidence Low, not measured.
- Final board MUT4, physical drive/running/permit masks zero, DMA attached, Worker PID 476 NRestarts=0 active, boot service success. No external devices tested.
Evidence: evidence/full-pl-reload-stress-20261207.json, evidence/dma-overlay-stress-20261207.json, evidence/mut4-implementation-summary.json.
Install dt_context.py beside plctl-v2.py and DMA CLI files; requires dtc, fdtget, fdtput. Repackage changed DTS with corresponding manifest. Preserve all old firmware hashes separately if retaining rollback images.
