# MUT6 actual bench acceptance, 2026-12-07

Hardware ID 0x4d555436, profile multi_ring_live. Vivado 2023.1 first routed WNS -0.046 ns rejected; post-route Explore optimization WNS +0.023 ns WHS +0.030 ns. 67 dynamic IOBUFs and dedicated CH66 input; DRC 0 errors, 4 warnings. LUT 19213/53200, FF 15180/106400, BRAM 3/140, DSP 0/220, estimated 1.875 W (Low confidence). Firmware SHA256 407b55f62c9bd35bf7793847627aa820a51f316386c1725e4d669cb54a417bf9, module SHA256 0300e90bd52966d2f8ae7ea7ae5b07880bd53d044b468d1c1fd25a9c3d1895d8.
Actual results:
- 100 kHz: 128 periods, 32 MiB, 20.972920079 s, errors=0.
- 5 MHz: 256 periods, 64 MiB, 0.840234265 s, errors=0.
- 10 MHz: 256 periods, 64 MiB, 0.420845637 s, errors=0.
- 2 MHz: 9216 periods, 576 wraps, 2415919104 bytes, 150994944 frames, 75.498681447 s, 9216 callbacks, errors=0. Crosses 32-bit timestamp and 27-bit sample-count wrap.
- 10 MHz: 6144 periods, 384 wraps, 1610612736 bytes, 100663296 frames, 10.067729820 s, 6144 callbacks, errors=0.
- User stream 100 kHz: 96 periods, 1572864 frames, 25165824 bytes. File /home/root/pl-control/captures/ring-1796655689980182487.bin SHA256 b63edaf525b300c1c6df015239b8c78a4c2577b1969b44667e0d7f02d40976e4 verified. High-rate kernel totals are not disk throughput.
- Consumer stopped after first period: RING_EXPIRED periods=1 terminated, safe detach/attach + loopback PASS. Normal ring-recover command likewise PASS. Immediate direct reuse without driver lifecycle not qualified; use ring-recover.
- 10000 AXI echo, four engines, 68 logical-channel regression (67 bidirectional + CH66 dedicated input), 2 MHz cyclic acquisition concurrently with four protocol engines and GPIO (busy before/after 15, payloads checked). Physical drive zero.
- 20 cyclic capture/reload tests, 80 MiB total, zero new overlay warnings; SUnreclaim 6628 -> 6772 KiB, MemAvailable 901816 -> 901868 KiB, CmaFree 2892 -> 3908 KiB. Not proof of no leak.
- Systemd no-overlay auto-load and DMA attach multi_ring_live passed. Final 1 MiB loopback 393.536 MB/s; Worker PID476 NRestarts0; same boot ID, no physical cold boot. Final guard allow=false and all output/permit/running masks zero. Reports deployed /home/root/pl-control/reports/multi_ring_live, verified by hash.
- Firmware can continue based on consumer progress, not a fixed 9/10s capture timeout. Qualification sessions measured above, not infinite-duration proof. Kernel test command capped at 120s, user-stream command capped at 1h; high-rate disk recording not qualified.
- External hardwired independent power cutoff, actual peripheral signal/waveform tests, physical guard cutoff/watchdog validation, actual cold boot, long duration memory leak and production timing margins remain unqualified. No external actuator energized.
