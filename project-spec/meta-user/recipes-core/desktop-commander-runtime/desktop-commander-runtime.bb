SUMMARY = "AX7020 Desktop Commander Worker runtime"
DESCRIPTION = "systemd-managed ARMv7 Desktop Commander Worker runtime with persistent SD storage and Ethernet bootstrap"
LICENSE = "CLOSED"

SRC_URI = " \
    file://ax7020-storage-setup \
    file://ax7020-storage-cleanup \
    file://ax7020-network-start \
    file://ax7020-dcm-preflight \
    file://ax7020-dcm-start \
    file://ax7020-dcm.env \
    file://10-ax7020-dns.conf \
    file://ax7020-storage.service \
    file://ax7020-network.service \
    file://desktop-commander.service \
"

S = "${WORKDIR}"

inherit systemd

SYSTEMD_SERVICE:${PN} = "ax7020-storage.service ax7020-network.service desktop-commander.service"
SYSTEMD_AUTO_ENABLE:${PN} = "enable"

RDEPENDS:${PN} += " \
    bash \
    iproute2 \
    kmod \
    python3-modules \
    util-linux \
    util-linux-mount \
    util-linux-umount \
    util-linux-mountpoint \
    util-linux-losetup \
    e2fsprogs \
    e2fsprogs-resize2fs \
    ca-certificates \
    libstdc++ \
    libgcc \
    libatomic \
    systemd-serialgetty \
"

do_install() {
    install -d ${D}${libexecdir}
    install -d ${D}${systemd_system_unitdir}
    install -d ${D}${sysconfdir}/default
    install -d ${D}${sysconfdir}/systemd/resolved.conf.d
    install -d ${D}${sysconfdir}/systemd/system/getty.target.wants

    install -m 0755 ${WORKDIR}/ax7020-storage-setup ${D}${libexecdir}/
    install -m 0755 ${WORKDIR}/ax7020-storage-cleanup ${D}${libexecdir}/
    install -m 0755 ${WORKDIR}/ax7020-network-start ${D}${libexecdir}/
    install -m 0755 ${WORKDIR}/ax7020-dcm-preflight ${D}${libexecdir}/
    install -m 0755 ${WORKDIR}/ax7020-dcm-start ${D}${libexecdir}/

    install -m 0644 ${WORKDIR}/ax7020-storage.service ${D}${systemd_system_unitdir}/
    install -m 0644 ${WORKDIR}/ax7020-network.service ${D}${systemd_system_unitdir}/
    install -m 0644 ${WORKDIR}/desktop-commander.service ${D}${systemd_system_unitdir}/
    install -m 0644 ${WORKDIR}/ax7020-dcm.env ${D}${sysconfdir}/default/ax7020-dcm
    install -m 0644 ${WORKDIR}/10-ax7020-dns.conf ${D}${sysconfdir}/systemd/resolved.conf.d/

    ln -sf ${systemd_system_unitdir}/serial-getty@.service ${D}${sysconfdir}/systemd/system/getty.target.wants/serial-getty@ttyPS0.service
}

FILES:${PN} += " \
    ${libexecdir}/ax7020-storage-setup \
    ${libexecdir}/ax7020-storage-cleanup \
    ${libexecdir}/ax7020-network-start \
    ${libexecdir}/ax7020-dcm-preflight \
    ${libexecdir}/ax7020-dcm-start \
    ${systemd_system_unitdir}/ax7020-storage.service \
    ${systemd_system_unitdir}/ax7020-network.service \
    ${systemd_system_unitdir}/desktop-commander.service \
    ${sysconfdir}/default/ax7020-dcm \
    ${sysconfdir}/systemd/resolved.conf.d/10-ax7020-dns.conf \
    ${sysconfdir}/systemd/system/getty.target.wants/serial-getty@ttyPS0.service \
"
