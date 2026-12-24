# RB-01 Server cooling fan failure

fault: cooling_fan_failure
action: drain_host

## Symptoms
One host shows a falling fan_rpm while cpu_temp_c rises. Rack neighbours keep a normal inlet temperature.

## Diagnosis
Compare the host with its rack neighbours. If only this host is hot and fan_rpm is low, the fan is the cause, not room cooling.

## Response
Drain the host, then replace the fan tray. Do not restart the service: the temperature will not improve.
