from semantic_kernel.functions import kernel_function
from dummy_system import notify_slack, save_ticket
import json
from datetime import datetime

class NotificationPlugin:

    @kernel_function(
        name="send_slack_alert",
        description="Send a real formatted alert to a Slack channel"
    )
    def send_slack_alert(self, channel: str, message: str, severity: str = "P2") -> str:
        notify_slack(channel, message, severity)
        return json.dumps({"channel": channel, "status": "sent",
                           "message_preview": message[:80]})

    @kernel_function(
        name="create_incident_ticket",
        description="Create a real incident ticket saved to disk"
    )
    def create_incident_ticket(self, title: str, description: str, severity: str) -> str:
        ticket_id = f"INC-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        ticket = {
            "ticket_id": ticket_id,
            "title": title,
            "severity": severity,
            "description": description,
            "status": "open",
            "created_at": datetime.utcnow().isoformat(),
        }
        save_ticket(ticket)
        return json.dumps(ticket)

    @kernel_function(
        name="send_post_mortem_report",
        description="Send a post-mortem report to the team channel"
    )
    def send_post_mortem_report(self, incident_summary: str,
                                actions_taken: str, channel: str = "incidents") -> str:
        full_msg = f"POST-MORTEM\n{incident_summary}\n\nActions taken:\n{actions_taken}"
        notify_slack(channel, full_msg, "P1")
        return json.dumps({"status": "sent", "type": "post_mortem", "channel": channel})