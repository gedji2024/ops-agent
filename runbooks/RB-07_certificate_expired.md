# RB-07 TLS certificate expired

fault: certificate_expired
action: rotate_certificate

## Symptoms
error_rate_pct jumps suddenly while hardware metrics are normal. Logs show 'certificate has expired'.

## Diagnosis
Search logs for TLS handshake failures and expiry messages.

## Response
Rotate the certificate and check the renewal job.
