from semantic_kernel.functions import kernel_function
from dummy_system import SERVICES, LOGS, DEPLOYMENTS
import json

class DiagnosticsPlugin:

    @kernel_function(
        name="check_service_health",
        description="Check the real health status of a service"
    )
    def check_service_health(self, service_name: str) -> str:
        # Look up the service name — try partial match too
        key = service_name.lower()
        health = None
        for svc_key in SERVICES:
            if svc_key in key or key in svc_key:
                health = SERVICES[svc_key].copy()
                health["service"] = svc_key
                break
        if not health:
            health = {"service": service_name, "status": "unknown",
                      "note": "Service not found in registry"}
        print(f"  [DIAGNOSTICS] Health check for '{service_name}': {health['status']}")
        return json.dumps(health)

    @kernel_function(
        name="fetch_recent_logs",
        description="Fetch real recent error logs for a service"
    )
    def fetch_recent_logs(self, service_name: str, lines: int = 20) -> str:
        key = service_name.lower()
        logs = []
        for svc_key in LOGS:
            if svc_key in key or key in svc_key:
                logs = LOGS[svc_key]
                break
        if not logs:
            logs = [f"INFO - {service_name} has no recent errors in registry"]
        print(f"  [DIAGNOSTICS] Fetched {len(logs)} log lines for '{service_name}'")
        return json.dumps({"service": service_name, "log_count": len(logs), "logs": logs})

    @kernel_function(
        name="check_recent_deployments",
        description="Check real deployment history for a service"
    )
    def check_recent_deployments(self, service_name: str) -> str:
        key = service_name.lower()
        deploy = None
        for svc_key in DEPLOYMENTS:
            if svc_key in key or key in svc_key:
                deploy = DEPLOYMENTS[svc_key].copy()
                deploy["service"] = svc_key
                break
        if not deploy:
            deploy = {"service": service_name, "risk": "UNKNOWN",
                      "note": "No deployment history found"}
        print(f"  [DIAGNOSTICS] Deployment check for '{service_name}': risk={deploy.get('risk')}")
        return json.dumps(deploy)