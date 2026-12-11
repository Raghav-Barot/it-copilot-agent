# Runbook: Database Connection Pool Exhausted (RB-001)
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
