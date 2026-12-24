# RB-09 Database connection pool exhausted

fault: database_connections_exhausted
action: restart_service

## Symptoms
db_conn_used_pct is at 100 and requests wait for a connection. CPU is low because threads are blocked.

## Diagnosis
Check db_conn_used_pct and 'timeout acquiring connection' in logs.

## Response
Restart the service to release leaked connections, then review the pool size.
