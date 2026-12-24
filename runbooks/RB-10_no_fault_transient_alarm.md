# RB-10 Transient alarm without fault

fault: no_fault
action: no_action

## Symptoms
The alarm fired once and every metric is back in its normal range. Logs contain only routine messages.

## Diagnosis
Confirm that all metrics are normal on the host and that no error persists in logs.

## Response
Close the alarm. Do not act on a healthy host.
