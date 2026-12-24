# RB-06 Power supply redundancy lost

fault: power_supply_failure
action: page_facilities

## Symptoms
psu_ok_count drops from 2 to 1. The host keeps running without redundancy.

## Diagnosis
Check psu_ok_count and the BMC message about lost redundancy.

## Response
Page facilities to replace the unit. The host still works: do not restart it.
