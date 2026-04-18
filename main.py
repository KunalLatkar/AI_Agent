import asyncio
import json
import os
from dotenv import load_dotenv
from pathlib import Path

import google.generativeai as genai
from semantic_kernel import Kernel

from plugins.triage_plugin import TriagePlugin
from plugins.diagnostics_plugin import DiagnosticsPlugin
from plugins.remediation_plugin import RemediationPlugin
from plugins.notification_plugin import NotificationPlugin

# ── Load env ───────────────────────────────────────────────────
load_dotenv(dotenv_path=Path(__file__).parent / ".env")
API_KEY = os.getenv("GOOGLE_AI_API_KEY")
MODEL   = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

genai.configure(api_key=API_KEY)

# ── System prompt ──────────────────────────────────────────────
SYSTEM_PROMPT = """You are an Autonomous Incident Response Agent.
For every incident you receive, you MUST follow these steps in order:

STEP 1 - TRIAGE: Call Triage-classify_alert with the alert text.
STEP 2 - DIAGNOSE: Call Diagnostics-check_service_health, Diagnostics-fetch_recent_logs, and Diagnostics-check_recent_deployments.
STEP 3 - REMEDIATE: Based on diagnosis, call the appropriate Remediation function (restart_service, rollback_deployment, scale_service, or increase_connection_pool).
STEP 4 - NOTIFY: Call Notification-send_slack_alert and Notification-create_incident_ticket.
STEP 5 - REPORT: Call Notification-send_post_mortem_report with a full summary.

You must call tools — do not just describe what you would do. Always complete all 5 steps.
"""

# ── Build Semantic Kernel tool registry ────────────────────────
def build_tool_registry(kernel: Kernel) -> dict:
    tool_declarations = []
    tool_map = {}

    for plugin_name, plugin in kernel.plugins.items():
        for func_name, func in plugin.functions.items():
            full_name = f"{plugin_name}-{func_name}"

            params = {}
            required = []
            for p in func.parameters:
                params[p.name] = {"type": "string", "description": p.description or p.name}
                if p.is_required:
                    required.append(p.name)

            tool_declarations.append({
                "name": full_name.replace("-", "_"),
                "description": func.description or func_name,
                "parameters": {
                    "type": "object",
                    "properties": params,
                    "required": required,
                }
            })
            tool_map[full_name.replace("-", "_")] = func

    return tool_declarations, tool_map


# ── Agentic loop ───────────────────────────────────────────────
async def run_incident_agent(alert: str, model, kernel: Kernel, tool_declarations: list, tool_map: dict):
    print(f"\n{'='*60}")
    print(f"🚨 INCOMING ALERT: {alert}")
    print(f"{'='*60}\n")
    print("🤖 Agent starting incident response...\n")

    chat = model.start_chat()
    message = f"New incident alert:\n\n{alert}\n\nHandle this end-to-end using all available tools."

    max_steps = 15
    for step in range(max_steps):
        response = chat.send_message(message)
        candidate = response.candidates[0]

        tool_calls_found = False
        tool_results = []

        for part in candidate.content.parts:
            if hasattr(part, "function_call") and part.function_call.name:
                tool_calls_found = True
                fn_name = part.function_call.name
                fn_args = dict(part.function_call.args)

                print(f"  🔧 Calling tool: {fn_name}({fn_args})")

                if fn_name in tool_map:
                    sk_func = tool_map[fn_name]
                    try:
                        result = await kernel.invoke(sk_func, **fn_args)
                        result_str = str(result)
                    except Exception as e:
                        result_str = f"Error: {str(e)}"
                else:
                    result_str = f"Tool '{fn_name}' not found."

                print(f"  ✅ Result: {result_str[:120]}...")

                tool_results.append(
                    genai.protos.Part(
                        function_response=genai.protos.FunctionResponse(
                            name=fn_name,
                            response={"result": result_str}
                        )
                    )
                )

        if tool_calls_found and tool_results:
            message = genai.protos.Content(role="user", parts=tool_results)
            continue

        # Final text response
        final_text = ""
        for part in candidate.content.parts:
            if hasattr(part, "text") and part.text:
                final_text += part.text

        if final_text:
            print("\n" + "="*60)
            print("📋 AGENT FINAL REPORT:")
            print("="*60)
            print(final_text)
            print("="*60 + "\n")
            return

    print("⚠️  Max steps reached.")


# ── Interactive CLI ────────────────────────────────────────────
async def main():
    # Build kernel and tools once — reused across all alerts
    kernel = Kernel()
    kernel.add_plugin(TriagePlugin(),       plugin_name="Triage")
    kernel.add_plugin(DiagnosticsPlugin(),  plugin_name="Diagnostics")
    kernel.add_plugin(RemediationPlugin(),  plugin_name="Remediation")
    kernel.add_plugin(NotificationPlugin(), plugin_name="Notification")

    tool_declarations, tool_map = build_tool_registry(kernel)

    model = genai.GenerativeModel(
        model_name=MODEL,
        system_instruction=SYSTEM_PROMPT,
        tools=[{"function_declarations": tool_declarations}],
    )

    # Print welcome banner
    print("\n" + "="*60)
    print("   🛡️  AUTONOMOUS INCIDENT RESPONSE SYSTEM")
    print("   Powered by Gemini + Semantic Kernel")
    print("="*60)
    print("Type your incident alert and press Enter.")
    print("Type 'quit' or 'exit' to stop.\n")
    print("Example alerts you can try:")
    print("  • Database connection pool exhausted on orders-service")
    print("  • Memory usage on payment-service reached 95%")
    print("  • Kubernetes pod crashing on checkout deployment")
    print("  • CPU spike to 98% on auth-service\n")

    # Main input loop
    while True:
        try:
            alert = input("🔔 Enter alert: ").strip()

            if not alert:
                print("  ⚠️  Please enter an alert message.\n")
                continue

            if alert.lower() in ("quit", "exit", "q"):
                print("\n👋 Shutting down Incident Response System. Goodbye!\n")
                break

            await run_incident_agent(alert, model, kernel, tool_declarations, tool_map)

            print("\n" + "-"*60)
            print("Ready for next alert...")
            print("-"*60 + "\n")

        except KeyboardInterrupt:
            print("\n\n👋 Interrupted. Shutting down. Goodbye!\n")
            break


if __name__ == "__main__":
    asyncio.run(main())