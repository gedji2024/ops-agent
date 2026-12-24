# RB-02 Room cooling unit (CRAC) failure

fault: room_cooling_failure
action: page_facilities

## Symptoms
inlet_temp_c rises on several hosts of the same rack at once. Fans speed up to compensate, so fan_rpm is high.

## Diagnosis
Check the rack neighbours. A shared inlet temperature rise points to the cooling unit, not to a server fan.

## Response
Page the facilities team. Draining a single host does not help because the whole rack is affected.
