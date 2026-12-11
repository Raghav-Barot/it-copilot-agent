# Runbook: Payment API Upstream 500 Timeout (RB-005)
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
