#!/usr/bin/env bash
# Run on the Proxmox host. Guest 107 is the existing JARVIS container.
set -u
guest=${1:-107}

pveversion
uname -r
lscpu | awk '/^(CPU\(s\):|Model name:)/'
free -h
lspci -Dnnk -d 10de:
for device in /sys/bus/pci/devices/*; do
    [[ $(cat "$device/vendor") == 0x10de && $(cat "$device/class") == 0x03* ]] || continue
    printf 'GPU %s IOMMU group: ' "${device##*/}"
    if [[ -e "$device/iommu_group" ]]; then
        readlink "$device/iommu_group"
        ls "$device/iommu_group/devices"
    else
        printf 'unavailable\n'
    fi
done
if command -v nvidia-smi >/dev/null; then
    nvidia-smi -q | awk '/^[[:space:]]*(Driver Version|CUDA Version)[[:space:]]*:/ {print}'
    nvidia-smi --query-gpu=name,pci.bus_id,driver_version,compute_cap,memory.total,memory.used,temperature.gpu --format=csv
else
    printf 'nvidia-smi is unavailable. NVIDIA module version, if present:\n'
    modinfo -F version nvidia 2>/dev/null || true
fi
printf 'Configured VM PCI assignments:\n'
awk '/^hostpci[0-9]+:/ {print FILENAME, $0}' /etc/pve/qemu-server/*.conf 2>/dev/null || true
pct status "$guest"
pct config "$guest" --current | awk '/^(cores|cpulimit|memory|swap):/; /^rootfs:/ && match($0, /size=[^,[:space:]]+/) {print "rootfs " substr($0, RSTART, RLENGTH)}'
pct exec "$guest" -- sh -c 'nproc; free -h; df -h /; ls -d /dev/nvidia* /dev/dri/renderD* 2>/dev/null || true'
