# dummy_system.py  —  fake infrastructure that behaves like a real system
import json
import os
from datetime import datetime

LOG_FILE = "incident_log.json"

# ── Fake service registry ──────────────────────────────────────
# This simulates what you'd get from CloudWatch / Datadog / k8s
SERVICES = {
    "api": {
        "status": "degraded",
        "latency_ms": 2400,
        "error_rate": "42%",
        "cpu": "78%",
        "memory": "65%",
    },
    "database": {
        "status": "down",
        "connections_used": 100,
        "connections_max": 100,
        "last_error": "max_connections reached",
    },
    "payment-service": {
        "status": "degraded",
        "memory": "95%",
        "restarts": 4,
        "cpu": "45%",
    },
    "auth-service": {
        "status": "healthy",
        "latency_ms": 120,
        "error_rate": "0.1%",
        "cpu": "91%",   # CPU spike
        "memory": "40%",
    },
    "orders-service": {
        "status": "degraded",
        "db_pool_used": 100,
        "db_pool_max": 100,
        "error_rate": "18%",
    },
}

# ── Fake logs per service ──────────────────────────────────────
LOGS = {
    "api": [
        "ERROR 10:23:01 - Connection pool exhausted",
        "ERROR 10:23:05 - Timeout connecting to db:5432 after 30000ms",
        "ERROR 10:23:10 - HTTP 503 returned to 1243 clients",
        "WARN  10:22:45 - Memory usage at 65%, approaching threshold",
    ],
    "database": [
        "FATAL 10:22:50 - max_connections reached (100/100)",
        "ERROR 10:22:55 - Unable to acquire lock on table 'orders'",
        "ERROR 10:23:00 - Deadlock detected, rolling back transaction",
        "ERROR 10:23:05 - New connection refused: pool full",
    ],
    "payment-service": [
        "ERROR 10:20:01 - OOMKilled: container exceeded memory limit",
        "WARN  10:20:30 - Memory at 95%, GC pressure increasing",
        "ERROR 10:21:00 - Pod restarted (restart #4)",
        "ERROR 10:21:30 - Health check failed, removing from load balancer",
    ],
    "auth-service": [
        "WARN  10:19:00 - CPU spike detected: 91%",
        "WARN  10:19:30 - Token validation taking 800ms (normal: 50ms)",
        "INFO  10:20:00 - Service healthy, high load suspected",
    ],
    "orders-service": [
        "ERROR 10:18:00 - DB connection pool exhausted (100/100)",
        "ERROR 10:18:10 - Failed to process order #8821: no DB connection",
        "WARN  10:18:20 - Queuing requests, 340 pending",
    ],
}

# ── Fake deployment history ────────────────────────────────────
DEPLOYMENTS = {
    "api": {
        "version": "v3.1.2",
        "previous": "v3.1.1",
        "deployed_at": "10:45:00 UTC",
        "minutes_before_incident": 38,
        "changes": ["Updated DB pool config", "Added /v2/orders endpoint"],
        "risk": "HIGH",
    },
    "database": {
        "version": "v5.7.4",
        "previous": "v5.7.3",
        "deployed_at": "08:00:00 UTC",
        "minutes_before_incident": 143,
        "changes": ["Routine security patch"],
        "risk": "LOW",
    },
    "payment-service": {
        "version": "v2.0.1",
        "previous": "v2.0.0",
        "deployed_at": "09:55:00 UTC",
        "minutes_before_incident": 25,
        "changes": ["Increased image processing batch size 10x"],
        "risk": "HIGH",
    },
    "auth-service": {
        "version": "v1.8.0",
        "previous": "v1.7.9",
        "deployed_at": "07:00:00 UTC",
        "minutes_before_incident": 200,
        "changes": ["New JWT signing algorithm"],
        "risk": "LOW",
    },
    "orders-service": {
        "version": "v4.2.0",
        "previous": "v4.1.9",
        "deployed_at": "10:30:00 UTC",
        "minutes_before_incident": 50,
        "changes": ["Increased concurrent order processing threads"],
        "risk": "MEDIUM",
    },
}

# ── Ticket store (written to disk) ────────────────────────────
def save_ticket(ticket: dict):
    tickets = []
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE) as f:
            tickets = json.load(f)
    tickets.append(ticket)
    with open(LOG_FILE, "w") as f:
        json.dump(tickets, f, indent=2)
    print(f"  [DISK] Ticket saved to {LOG_FILE}")

# ── Slack-like notifier (prints to terminal with formatting) ──
def notify_slack(channel: str, message: str, severity: str):
    colors = {"P1": "🔴", "P2": "🟠", "P3": "🟡", "P4": "🟢", "critical": "🔴"}
    icon = colors.get(severity.upper(), "⚪")
    border = "─" * 50
    print(f"\n  ┌{border}┐")
    print(f"  │ SLACK → #{channel:<47}│")
    print(f"  │ {icon} [{severity.upper()}]" + " " * (46 - len(severity)) + "│")
    for line in message.split("\n"):
        print(f"  │ {line:<49}│")
    print(f"  └{border}┘")

# ── Remediation action log ─────────────────────────────────────
def log_action(action: str, service: str, detail: str):
    print(f"\n  ⚡ ACTION EXECUTED")
    print(f"     Action  : {action}")
    print(f"     Service : {service}")
    print(f"     Detail  : {detail}")
    print(f"     Time    : {datetime.utcnow().strftime('%H:%M:%S UTC')}")