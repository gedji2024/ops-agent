# RB-04 Memory leak

fault: memory_leak
action: restart_service

## Symptoms
mem_used_pct climbs steadily without a matching traffic increase, then the kernel OOM killer stops the process.

## Diagnosis
Look for a steady climb of mem_used_pct and OOM messages in logs.

## Response
Restart the service to recover, then open a defect for the leak.
