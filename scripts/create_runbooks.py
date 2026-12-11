from pathlib import Path

RUNBOOKS_DIR = Path("data/runbooks")
RUNBOOKS_DIR.mkdir(parents=True, exist_ok=True)

RUNBOOKS = {
    "db_connection_pool.md": """# Runbook: Database Connection Pool Exhausted (RB-001)
Service: db-proxy
Error Pattern: ConnectionPoolExhausted, max_connections reached, query timeout 30000ms
Severity: HIGH

## Root Cause
Long-running queries or leaked connections are holding all 100 slots in the connection pool.

## Immediate Fix
1. Inspect active connections: `SELECT pid, state, query_start, query FROM pg_stat_activity WHERE state != 'idle';`
2. Terminate idle-in-transaction sessions older than 5 minutes: `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle in transaction' AND now() - state_change > interval '5 minutes';`
3. Restart `db-proxy` with `max_connections=150` and `idle_timeout=60s`.
4. Verify pool utilization drops below 70% in monitoring.
""",
    "ssl_cert_expiry.md": """# Runbook: TLS / SSL Certificate Expiring (RB-002)
Service: web-gateway
Error Pattern: TLS_CERT_EXPIRING, SSL certificate expires in 48 hours
Severity: CRITICAL

## Root Cause
Automated certificate renewal (Certbot / ACM) failed or DNS validation record was modified.

## Immediate Fix
1. Check current certificate expiry: `openssl s_client -connect api.myapp.com:443 -servername api.myapp.com | openssl x509 -noout -dates`
2. Run manual renewal: `sudo certbot renew --force-renewal` (or verify DNS CNAME validation in AWS ACM).
3. Reload gateway without downtime: `sudo systemctl reload nginx`
4. Confirm new expiry date is > 60 days out.
""",
    "disk_space_critical.md": """# Runbook: Disk Space Critical on /var/log (RB-003)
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
""",
    "redis_connection_error.md": """# Runbook: Redis Cache Connection Refused (RB-004)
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
""",
    "payment_gateway_500.md": """# Runbook: Payment API Upstream 500 Timeout (RB-005)
Service: payment-api
Error Pattern: HTTP 500 InternalServerError, Upstream gateway timeout on /v1/charge
Severity: CRITICAL

## Root Cause
External payment processor is experiencing elevated latency or degraded availability, causing retry exhaustion.

## Immediate Fix
1. Check the payment provider's status page for active outages.
2. Enable circuit-breaker fallback / queue mode so failed charges are not double-billed: set `PAYMENT_QUEUE_MODE=true`.
3. Inspect idempotency keys in `/v1/charge` logs before replaying failed transactions.
4. Notify finance/support team if outage exceeds 10 minutes.
""",
}

for filename, content in RUNBOOKS.items():
    (RUNBOOKS_DIR / filename).write_text(content.strip() + "\n", encoding="utf-8")

print(f"Created {len(RUNBOOKS)} runbooks in {RUNBOOKS_DIR}")
