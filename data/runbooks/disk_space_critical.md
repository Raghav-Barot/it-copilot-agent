# Runbook: Disk Space Critical on /var/log (RB-003)
Service: order-worker
Error Pattern: DiskSpaceCritical, /var/log partition at 96% capacity
Severity: HIGH

## Root Cause
Unrotated application logs or core dumps filled the `/var/log` mount point.

## Immediate Fix
1. Identify largest files: `du -sh /var/log/* | sort -hr | head -n 10`
2. Compress or purge logs older than 7 days: `find /var/log -name "*.log" -mtime +7 -delete`
3. Force logrotate: `sudo logrotate -f /etc/logrotate.conf`
4. Verify free space with `df -h /var/log` (target usage < 75%).
