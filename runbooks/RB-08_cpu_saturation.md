# RB-08 CPU saturation

fault: cpu_saturation
action: scale_out

## Symptoms
cpu_util_pct stays above 95 and requests queue up. Memory and disk stay normal.

## Diagnosis
Check that cpu_util_pct is saturated and that request volume (rps) increased.

## Response
Add a replica. Restarting drops traffic without adding capacity.
