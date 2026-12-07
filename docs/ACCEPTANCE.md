# Functional acceptance record - 2026-12-07

## Build and board evidence

- Original PetaLinux build: successful; 4066 tasks, Linux 6.1.5-xilinx-v2023.1, systemd 251.8.
- Original rootfs.ext4: 172401664 bytes, SHA256 05f4df57c4ed3e4d4f5686665161f08fede42e015505694fd3fe5ed7a608b82a (source image checksum; SD raw readback was not independently returned).
- Board root filesystem: /dev/mmcblk0p2 ext4; online resize2fs 1.46.5 returned 0; df -h / 5.1G total, 93.1M used, 4.8G available.
- Storage and network units enabled and active; static Ethernet reachable; HTTPS request without authentication returned 401; NTP reported 6 packets, offset +10.981 ms before cold boot.
- Worker preflight passed; service active/running; control-plane metadata fetched; local HTTP health 200.
- Forced SIGKILL of main PID 938: auto-restart, new PID 1051, restart count 21 -> 22, active/running, successful result.

## Cold boot and end-to-end remote call (user-supplied separate plugin report)

    hostname=ax7020-v61
    device tree model=ALINX AX7020 PetaLinux Desktop Commander
    architecture=armv7l
    PID1=systemd
    service enabled=enabled
    service active=active
    MainPID=476
    NRestarts=0
    ExecMainStartTimestampMonotonic=19510814
    ActiveEnterTimestampMonotonic=19511152
    /dev/root 5.1G 93.1M 4.8G 2% /

Worker start was 19.51 seconds on the kernel monotonic clock; this is not measured from physical power-on. The supplied report confirms a successful MCP remote command after cold boot without manual service start. Windows independently confirmed the post-boot serial login prompt, ping and SSH availability.

## Limits

Functional cold boot and process recovery passed. Long-duration reliability, extended network outage recovery, upgrade regression, raw SD readback and a fresh build from the consolidated source overlay have not been fully verified. The rootfs build manifest describes the original build, not the subsequently patched live filesystem.
