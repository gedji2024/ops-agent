# RB-03 Disk full

fault: disk_full
action: rotate_logs

## Symptoms
disk_used_pct is close to 100. Writes fail and logs show 'No space left on device'.

## Diagnosis
Confirm disk_used_pct above 95 and write errors in logs.

## Response
Rotate and compress logs. Never delete data volumes.
