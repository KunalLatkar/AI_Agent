from semantic_kernel.functions import kernel_function
from semantic_kernel.functions.kernel_function_decorator import kernel_function
import json

class TriagePlugin:
    """Classifies incoming alerts by severity and type."""

    @kernel_function(
        name="classify_alert",
        description="Classify an incident alert by severity (P1-P4) and category"
    )
    def classify_alert(self, alert_text: str) -> str:
        """
        Simulates alert triage logic.
        In production, this would call your monitoring APIs.
        """
        alert_lower = alert_text.lower()

        # Severity heuristics
        if any(kw in alert_lower for kw in ["down", "outage", "critical", "500 error", "database"]):
            severity = "P1"
            action = "immediate"
        elif any(kw in alert_lower for kw in ["slow", "latency", "degraded", "memory"]):
            severity = "P2"
            action = "urgent"
        elif any(kw in alert_lower for kw in ["warning", "disk", "cpu"]):
            severity = "P3"
            action = "monitor"
        else:
            severity = "P4"
            action = "log"

        # Category detection
        if any(kw in alert_lower for kw in ["database", "db", "postgres", "mysql"]):
            category = "database"
        elif any(kw in alert_lower for kw in ["api", "endpoint", "http", "request"]):
            category = "api"
        elif any(kw in alert_lower for kw in ["memory", "cpu", "disk", "resource"]):
            category = "infrastructure"
        elif any(kw in alert_lower for kw in ["deploy", "pod", "container", "kubernetes"]):
            category = "deployment"
        else:
            category = "general"

        result = {
            "severity": severity,
            "category": category,
            "recommended_action": action,
            "summary": f"[{severity}] {category.upper()} incident detected. Action: {action}"
        }
        return json.dumps(result)