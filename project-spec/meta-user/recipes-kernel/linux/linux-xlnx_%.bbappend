FILESEXTRAPATHS:prepend := "${THISDIR}/${PN}:"

SRC_URI:append = " file://bsp.cfg"

FILESEXTRAPATHS:prepend := "${THISDIR}/linux-xlnx:"
SRC_URI += "file://user.cfg"
