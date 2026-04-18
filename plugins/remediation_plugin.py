from semantic_kernel.functions import kernel_function
from dummy_system import SERVICES, log_action
import json
from datetime import datetime

class RemediationPlugin:

    @kernel_function(
        name="restart_service",
        description="Restart a service to recover from errors"
    )
    def restart_service(self, service_name: str) -> str:
        log_action("RESTART", service_name, "Sending restart signal to service manager")
        # Update the dummy registry to reflect the action
        for key in SERVICES:
            if key in service_name.lower():
                SERVICES[key]["status"] = "restarting"
        return json.dumps({
            "action": "restart", "service": service_name,
            "status": "success", "eta_seconds": 90,
            "message": f"'{service_name}' restart initiated. ETA: 90s"
        })

    @kernel_function(
        name="rollback_deployment",
        description="Rollback a service to its previous stable version"
    )
    def rollback_deployment(self, service_name: str) -> str:
        from dummy_system import DEPLOYMENTS
        prev = "previous version"
        for key in DEPLOYMENTS:
            if key in service_name.lower():
                prev = DEPLOYMENTS[key].get("previous", prev)
        log_action("ROLLBACK", service_name, f"Rolling back to {prev}")
        return json.dumps({
            "action": "rollback", "service": service_name,
            "rolled_back_to": prev, "status": "success",
            "message": f"'{service_name}' rolled back to {prev}"
        })

    @kernel_function(
        name="scale_service",
        description="Scale a service up to handle increased load"
    )
    def scale_service(self, service_name: str, replicas: int = 5) -> str:
        log_action("SCALE", service_name, f"Scaling to {replicas} replicas")
        return json.dumps({
            "action": "scale", "service": service_name,
            "new_replicas": replicas, "status": "success",
            "message": f"'{service_name}' scaled to {replicas} replicas"
        })

    @kernel_function(
        name="increase_connection_pool",
        description="Increase database connection pool size"
    )
    def increase_connection_pool(self, service_name: str, pool_size: int = 200) -> str:
        log_action("POOL INCREASE", service_name, f"New pool size: {pool_size}")
        for key in SERVICES:
            if key in service_name.lower():
                if "db_pool_max" in SERVICES[key]:
                    SERVICES[key]["db_pool_max"] = pool_size
        return json.dumps({
            "action": "increase_connection_pool", "service": service_name,
            "new_pool_size": pool_size, "status": "success",
            "message": f"Connection pool for '{service_name}' increased to {pool_size}"
        })