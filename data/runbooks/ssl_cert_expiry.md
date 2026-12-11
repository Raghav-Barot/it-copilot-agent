# Runbook: TLS / SSL Certificate Expiring (RB-002)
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
