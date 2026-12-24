# RB-05 Network packet loss

fault: network_packet_loss
action: reroute_traffic

## Symptoms
packet_loss_pct is above 2 and retransmissions appear in logs, while CPU, memory and disk stay normal.

## Diagnosis
Check packet_loss_pct and link error messages such as CRC errors.

## Response
Reroute traffic to the standby link and ask the network team to inspect the cable or optic.
