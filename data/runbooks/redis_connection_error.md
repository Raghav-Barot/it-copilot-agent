# Runbook: Redis Cache Connection Refused (RB-004)
Service: auth-service
Error Pattern: RedisConnectionError, ECONNREFUSED, redis-01:6379
Severity: HIGH

## Root Cause
Redis daemon crashed (OOM killer) or security group / firewall blocked port 6379.

## Immediate Fix
1. Check Redis service status on `redis-01`: `sudo systemctl status redis`
2. Check kernel OOM logs: `dmesg -T | grep -i oom`
3. Restart Redis if stopped: `sudo systemctl restart redis` and test with `redis-cli -h redis-01 ping`.
4. Verify `auth-service` login/session refresh latency returns to normal.
