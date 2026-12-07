# PER2 68-channel platform acceptance (2026-12-07)

## Hardware scope
ALINX AX7020, J10 pins 3..36 and J11 pins 3..36; 68 unique package pins from vendor manual sections 7.4/7.5. Pinmap and XDC checked. All signals are configurable input or bounded digital/PWM output; input sampled continuously. Default no physical drive, weak pull-down. No external electrical drive performed in this acceptance.

## Actual host tests
- PIN_MAP_PASS channels=68 unique=68.
- Original inferred tristate OOC synthesis emitted 68 critical Synth 8-5799 converted tricell warnings. Its bitstream and XSA were quarantined under the ignored build directory and not deployed.
- Corrected architecture separates input/output/enable at the BD boundary and instantiates 68 explicit IOBUFs in per2_top.v. Corrected XSim: PER2_RTL_PASS requests=946 lanes=68 pwm=25/100.
- PER2_SCHEMA_PASS valid=68 channels invalid_cases=15.
- Vivado 2023.1 corrected build: WNS +0.294 ns, WHS +0.041 ns; bitgen DRC 0 errors; routed netlist PER2_IOBUF_COUNT=68; all T control nets nonconstant and driven; AXI_CONTROL_BUILD_PASS. Actual build elapsed 414.76 s.
- LUT 9594/53200 (18.03%), FF 7538/106400 (7.08%), BRAM 0/140, DSP 0/220.
- Bootgen packaged verified corrected build. Firmware SHA256 99770c65da574d982ef14b8e173b8bfd49980e1518fdc4df7d6ecd32b41f04c7
- Controller SHA256 897b14a20c00adce562d3ac6d53f7f1b64af6ee8a4f278b9cc05751e1c821ec6; pinmap SHA256 6c647dce970a81d4b96f6e79c09f1523db52b2b88ce80ba31c50c69bfb603a9b.

## Actual board tests
- Deployed firmware-per2, periphctl-v2.py, pinmap-per2.json and example-plan-v2.json to /home/root/pl-control. Verified hashes. Temporary transfer server terminated.
- PER1 -> PER2 runtime switch succeeded. FPGA Manager operating; overlay applied; two UIO devices; hardware ID PER2 verified by loader.
- PER2_ECHO_PASS 10000 transactions, 0 errors, 0.744847525 s.
- PER2_INDEPENDENT_PASS channels=68 physical_drive=0.
- 68-channel digital dry-run selected/observed mask 0xfffffffffffffffff, duration 0.385924 s. All 68 PWM dry-run selected/observed same mask, duration 0.302255 s. Physical permit zero in both.
- Mixed across both headers CH0,33,34,67: mask 0x80000000600000001, observed same, duration 1.202309 s, physical permit zero.
- PER2_SELFTEST_PASS; GLOBAL_STOP_PASS; unconfirmed physical drive rejected.
- Client-exit dry-run: 68 logical lanes started with 1 s lease and no physical drive; separate process after 2 s found all logical/running/drive/permit masks zero. PER2_LEASE_AFTER_CLIENT_EXIT_PASS.
- Ten successive input samples all 0x48002800000000, i.e. J11 pin4 F16 (CH35), pin6 F19 (CH37), pin20 J20 (CH51), pin23 M18 (CH54) read high. Reason not established; do not drive these pins before verifying wiring and electrical conditions. No input voltage measurement yet.
- Linux Boot ID unchanged and Worker PID 476, NRestarts 0, active. All physical-drive, logical-output, running, staged, permit masks zero at end. DTC base-address warnings persist; actual maps validated by loader.
- Current board left in PER2. Existing three firmware profiles retained.

## Limits
This is a validated internal 68-channel platform and routed physical IO architecture, not 68-pin electrical acceptance. Actual voltage/current, PWM waveforms, external input stimulus, independent cutoff, extended reliability and power-on PL initialization are pending. GPIO direction changes only with bounded output permit; weak pull-down does not guarantee safe external actuator state. Additional buses and analog peripherals require explicit pin ownership and external circuit verification. Timing results cover constrained internal paths; asynchronous external GPIO is not a timed external interface.
