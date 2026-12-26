#!/data/data/com.termux/files/usr/bin/bash
set -u
printf 'User: '; whoami
printf 'Model: '; getprop ro.product.model
printf 'Host time: '; date
uptime
printf 'Prefix: %s\n' "$PREFIX"
printf 'Services:\n'
for service in pdc-sshd sshd; do
  sv status "$PREFIX/var/service/$service" || printf 'Check failed: %s\n' "$service"
done
printf 'Boot markers:\n'
if [ -r "$HOME/pdc-boot.log" ]; then
  awk '/PDC BOOT V2 START/{s=1;e=0} /PDC BOOT V2 END/ && s{e=1} END{print "Latest V2 markers:", (!s ? "NO START" : (e ? "START + END" : "START only"))}' "$HOME/pdc-boot.log"
  grep -E 'PDC BOOT V2 (START|END)|exit code:|Checking services|pdc-sshd: ' "$HOME/pdc-boot.log" | tail -n 15
else
  printf 'Boot log unavailable\n'
fi
printf 'Available tools:\n'
for tool in python sqlite3 nginx git; do
  command -v "$tool" || printf '%s missing from PATH\n' "$tool"
done
df -h "$HOME"
free -h
printf 'End of checks\n'
# End
