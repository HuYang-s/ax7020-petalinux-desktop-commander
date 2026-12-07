# AX7020 PetaLinux Desktop Commander

Private source baseline for the ALINX AX7020 (Zynq-7020 / Cortex-A9) running PetaLinux 2023.1, Linux 6.1.5, systemd 251.8 and Desktop Commander Worker 0.3.8 (Node.js 22.23.5 armv7).

## Scope

This repository archives the actual PetaLinux project configuration, hardware handoff (XSA), selected meta-user recipes and systemd migration patch. The service recipe incorporates the fixes applied and validated on the board on 2026-12-07: the correct root home, POSIX shell variable handling, explicit tunnel selection, persistent resolved DNS, and the matching resize2fs package dependency.

The original image build passed and the subsequent on-device fixes passed functional testing. **The consolidated recipe has not yet been rebuilt or flashed as a new image.** This is a source overlay for an existing PetaLinux 2023.1 Zynq project, not a standalone SDK or a redistributable full SD image. No Qwen/NPU software is included; the XSA is the original hardware handoff.

## Rebuild and provisioning

1. Install licensed AMD PetaLinux 2023.1 and compatible hardware tools locally. Create a fresh Zynq project (or use the original ax7020-v61 project). Import the included XSA and overlay the selected project-spec files; preserve the generated base layer metadata.
2. Review the systemd-init-manager-zynq.patch against your installed vendor configuration before applying it. Configure the local account and strong unique password in PetaLinux rootfs configuration; the exported extra-user credential field was intentionally cleared. Configure DL_DIR/SSTATE_DIR locally. Review any required hardware-specific layers and build settings.
3. Run petalinux-config and petalinux-config -c rootfs as needed; ensure the Desktop Commander runtime recipe and systemd are selected. Run petalinux-build and inspect the rootfs manifest. Do not treat the consolidated overlay as rebuilt until this succeeds.
4. Prepare the FAT32 boot partition with BOOT.BIN, image.ub, boot.scr and the compatible worker.ext4 / worker-038.ext4 / dcm-state.ext4 images under dcm-worker/runtime. Obtain runtime binaries from the authorized original deployment. The state image must be created locally, never shared. Verify storage and network service requirements; the default local network is 192.168.77.2/24 via 192.168.77.1 and DNS 192.168.8.1; adapt to your network.
5. Provision the assigned Tunnel ID in /etc/default/ax7020-dcm-tunnel and provision a new runtime key locally using the worker launcher save command. Do not log or commit the key. Keep directory permissions 0700 and key permissions 0600. Run systemctl daemon-reload then systemctl start desktop-commander.service.
6. Check docs/ACCEPTANCE.md and run scripts/check-board.sh on the target. Perform a cold boot and an authorized remote call without manual service startup. Test failure recovery in a controlled maintenance window.

## Security and exclusions

No API keys, credential state images, passwords, raw SD backups, proprietary installer, generated rootfs, or large runtime binaries are included. Do not publish the private hardware handoff or third-party artifacts without checking redistribution terms. The Worker runs as root and should only be connected to a trusted, authorized MCP client; retain command restrictions and protect access to the network and account.

See docs/ACCEPTANCE.md for observed results and limitations. Long-duration reliability and a fresh build from this source snapshot remain separate validation tasks.
