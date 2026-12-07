# Live PS / PL acceptance - 2026-12-07

Actual MCP calls to AX7020-PetaLinux:
- Initial v1 load failed with firmware request error -2; removed only failed overlay after verifying no live UIO or PL nodes. Fixed firmware search path newline and successfully loaded v1: operating, overlay applied, uio0/uio1.
- Verified UIO name and address: ax7020-pl-command 0x41200000 size 0x10000; ax7020-pl-status 0x41210000 size 0x10000; offsets zero.
- V1 hardware ID 0x41584931, 37/37 patterns passed. Counter increased by 2018901 over nominal 20 ms.
- V1 seeded 10000 random command/response pairs: 0 errors, 0.235765552 s, 42415 pairs/s (Python user-space throughput, not AXI bandwidth); FCLK estimate 99990755 Hz.
- V2 Vivado 2023.1 build PASS: WNS +3.957 ns, WHS +0.049 ns, DRC 0 errors, 819 LUT and 1705 FF, no BRAM/DSP.
- V2 XSim: RTL_V2_PASS patterns=37 auto_off stale_trigger manual_off reset_off.
- V2 bitstream SHA256 a40b537a4dd7482f2fd862253d1e2a40ae5192784dc352519879029048a4e3fd
- V2 DTS SHA256 3a8362b8033b8a0dfe4de103358f074814dd700be00ea2390376073db718cf08
- Board v2 control program SHA256 9d935791bb9a9293f793f20ba9a558b507abf13010e3f0d507291f4f4ded6e8c
- V1 -> V2 switch: PL_PROFILE_LOAD_PASS=v2; ID 0x41584932, 37/37 patterns passed.
- V2 internal pulse: PL_INTERNAL_OUTPUT_HIGH, PL_AUTO_OFF_PASS elapsed_s=3.004, PULSE_RC=0; AXI selftest passed after pulse.
- V2 -> V1 -> V2 round trip: both profiles passed 37/37 patterns; COMMAND_CLEARED; ROUNDTRIP_PASS.
- Linux boot ID unchanged and Worker main PID 476, NRestarts=0 throughout; service active.
- No new kernel firmware-name leak warning after separating programming from UIO overlay. Standalone DTC emitted address-cell warnings; live 1/1 cells and UIO maps verified.
- Current board: v2 loaded, command cleared; no external device connected, no automatic PL load at boot.

The runtime configuration and bidirectional AXI communication are validated. External electrical measurements, mechanical actuation, independent hardware failsafe, extensive reconfiguration stress and boot-time PL auto-configuration remain separate gates. Board has the v1/v2 firmware packages and scripts, with no modifications to the SD boot files. Temporary transfer server was terminated.


## Physical W19 electrical acceptance (user-observed multimeter)

- External MOS module and clutch disconnected; unloaded multimeter connected to W19 and GND.
- User reported initial voltage 0 V and confirmed actual 3.3 V indication during the six remotely commanded pulses.
- Board-side six internal automatic-off results: 3.004, 3.005, 3.004, 3.006, 3.004, 3.005 s; command cleared at completion.
- A subsequent real MCP check returned operating/applied, v2 hardware ID 0x41584932, 37/37 patterns passed, COMMAND_CLEARED, Worker PID 476, NRestarts=0, ActiveState=active.
- End-to-end physical high-level output demonstrated. Post-pulse pin voltage and electrical timing waveform were not separately reported by the multimeter operator. Automatic off timing was measured by internal PL state polling, not an oscilloscope.
- No external actuator was energized. Loaded electrical operation, actuator feedback, independent failsafe and power-cycle PL configuration remain pending.
