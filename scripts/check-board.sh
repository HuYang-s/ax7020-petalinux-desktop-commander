#!/bin/sh
set -eu
hostname
uptime
uname -m
uname -r
cat /proc/1/comm
for unit in ax7020-storage.service ax7020-network.service desktop-commander.service; do
    systemctl is-enabled "$unit"
    systemctl is-active "$unit"
done
systemctl --no-pager show desktop-commander.service -p MainPID -p NRestarts -p ActiveEnterTimestampMonotonic
df -h /
timedatectl --no-pager
