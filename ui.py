import tkinter as tk
from tkinter import ttk, scrolledtext
import threading
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

import google.generativeai as genai
from semantic_kernel import Kernel

# ── Add project root to path so plugins import correctly ──────
sys.path.insert(0, str(Path(__file__).parent))

from plugins.triage_plugin import TriagePlugin
from plugins.diagnostics_plugin import DiagnosticsPlugin
from plugins.remediation_plugin import RemediationPlugin
from plugins.notification_plugin import NotificationPlugin

API_KEY = os.getenv("GOOGLE_AI_API_KEY")
MODEL   = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
genai.configure(api_key=API_KEY)

LOG_FILE = "incident_log.json"

# ── Colour palette ─────────────────────────────────────────────
BG        = "#0f1117"
BG2       = "#1a1d27"
BG3       = "#22263a"
ACCENT    = "#4f8ef7"
ACCENT2   = "#6ee7b7"
DANGER    = "#f87171"
WARNING   = "#fbbf24"
SUCCESS   = "#34d399"
TEXT      = "#e2e8f0"
TEXT2     = "#94a3b8"
BORDER    = "#2e3550"

SEVERITY_COLORS = {
    "P1": DANGER,
    "P2": WARNING,
    "P3": ACCENT,
    "P4": SUCCESS,
}

SAMPLE_ALERTS = [
    "CRITICAL: Production API returning 503 errors. Error rate 45% in last 5 minutes.",
    "WARNING: Database connection pool exhausted on orders-service. 100/100 connections used.",
    "ALERT: Memory usage on payment-service reached 95%. Pod restarting repeatedly.",
    "CPU spike to 91% on auth-service. Token validation latency increased 16x.",
    "Microservices failing intermittently, cascading failures during peak load.",
]

SYSTEM_PROMPT = """You are an Autonomous Incident Response Agent.
For every incident you receive, follow these steps in order:
STEP 1 - TRIAGE: Call Triage-classify_alert with the alert text.
STEP 2 - DIAGNOSE: Call Diagnostics-check_service_health, Diagnostics-fetch_recent_logs, and Diagnostics-check_recent_deployments.
STEP 3 - REMEDIATE: Call the appropriate Remediation function based on diagnosis.
STEP 4 - NOTIFY: Call Notification-send_slack_alert and Notification-create_incident_ticket.
STEP 5 - REPORT: Call Notification-send_post_mortem_report with a full summary.
Be concise. Call each tool only once. Always complete all 5 steps."""

import re, time

def build_tool_registry(kernel):
    tool_declarations, tool_map = [], {}
    for plugin_name, plugin in kernel.plugins.items():
        for func_name, func in plugin.functions.items():
            full_name = f"{plugin_name}-{func_name}"
            params, required = {}, []
            for p in func.parameters:
                params[p.name] = {"type": "string", "description": p.description or p.name}
                if p.is_required:
                    required.append(p.name)
            tool_declarations.append({
                "name": full_name.replace("-", "_"),
                "description": func.description or func_name,
                "parameters": {"type": "object", "properties": params, "required": required},
            })
            tool_map[full_name.replace("-", "_")] = func
    return tool_declarations, tool_map

def send_with_retry(chat, message, max_retries=5):
    for attempt in range(max_retries):
        try:
            return chat.send_message(message)
        except Exception as e:
            error_str = str(e)
            if "429" in error_str or "quota" in error_str.lower() or "retry_delay" in error_str.lower():
                match = re.search(r'seconds:\s*(\d+)', error_str)
                wait = int(match.group(1)) + 2 if match else 30 * (attempt + 1)
                raise RateLimitError(wait)
            raise
    raise Exception("Max retries exceeded.")

class RateLimitError(Exception):
    def __init__(self, wait_seconds):
        self.wait_seconds = wait_seconds
        super().__init__(f"Rate limited. Wait {wait_seconds}s")


# ══════════════════════════════════════════════════════════════
#  Main Application
# ══════════════════════════════════════════════════════════════
class IncidentResponseApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Autonomous Incident Response System")
        self.root.geometry("1100x750")
        self.root.configure(bg=BG)
        self.root.minsize(900, 600)

        self.running = False
        self.kernel  = None
        self.model   = None
        self.tool_declarations = None
        self.tool_map = None

        self._build_ui()
        self._init_agent()

    # ── Build all UI widgets ───────────────────────────────────
    def _build_ui(self):
        # Title bar
        title_bar = tk.Frame(self.root, bg=BG2, height=52)
        title_bar.pack(fill="x")
        title_bar.pack_propagate(False)

        tk.Label(title_bar, text="🛡", font=("Segoe UI Emoji", 18),
                 bg=BG2, fg=ACCENT).pack(side="left", padx=(16, 6), pady=10)
        tk.Label(title_bar, text="Autonomous Incident Response System",
                 font=("Segoe UI", 13, "bold"), bg=BG2, fg=TEXT).pack(side="left", pady=10)

        self.status_dot = tk.Label(title_bar, text="●", font=("Segoe UI", 10),
                                   bg=BG2, fg=TEXT2)
        self.status_dot.pack(side="right", padx=(0, 6))
        self.status_label = tk.Label(title_bar, text="Initializing...",
                                     font=("Segoe UI", 9), bg=BG2, fg=TEXT2)
        self.status_label.pack(side="right", padx=(0, 2))

        # Main layout: left panel + right panel
        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True, padx=12, pady=10)

        left  = tk.Frame(main, bg=BG, width=340)
        left.pack(side="left", fill="y", padx=(0, 8))
        left.pack_propagate(False)

        right = tk.Frame(main, bg=BG)
        right.pack(side="left", fill="both", expand=True)

        self._build_left(left)
        self._build_right(right)

    def _build_left(self, parent):
        # ── Alert input section ────────────────────────────────
        self._section_label(parent, "New Alert")

        self.alert_text = tk.Text(parent, height=5, bg=BG3, fg=TEXT,
                                  insertbackground=ACCENT, relief="flat",
                                  font=("Segoe UI", 10), wrap="word",
                                  bd=0, padx=10, pady=8,
                                  highlightthickness=1,
                                  highlightbackground=BORDER,
                                  highlightcolor=ACCENT)
        self.alert_text.pack(fill="x", pady=(0, 8))
        self.alert_text.insert("1.0", "Type your alert here...")
        self.alert_text.bind("<FocusIn>",  self._clear_placeholder)
        self.alert_text.bind("<FocusOut>", self._restore_placeholder)

        self.submit_btn = tk.Button(
            parent, text="▶  Run Agent", font=("Segoe UI", 10, "bold"),
            bg=ACCENT, fg="white", activebackground="#3a7ae8",
            activeforeground="white", relief="flat", cursor="hand2",
            pady=8, command=self._on_submit
        )
        self.submit_btn.pack(fill="x", pady=(0, 12))

        # ── Sample alerts ──────────────────────────────────────
        self._section_label(parent, "Sample Alerts")
        for alert in SAMPLE_ALERTS:
            short = alert[:52] + "..." if len(alert) > 52 else alert
            btn = tk.Button(
                parent, text=short, font=("Segoe UI", 8),
                bg=BG3, fg=TEXT2, activebackground=BG2,
                activeforeground=TEXT, relief="flat", cursor="hand2",
                anchor="w", padx=10, pady=5, wraplength=300, justify="left",
                command=lambda a=alert: self._load_sample(a)
            )
            btn.pack(fill="x", pady=2)
            btn.bind("<Enter>", lambda e, b=btn: b.config(bg=BG2, fg=TEXT))
            btn.bind("<Leave>", lambda e, b=btn: b.config(bg=BG3, fg=TEXT2))

        # ── Ticket counter ─────────────────────────────────────
        tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", pady=12)
        self._section_label(parent, "Incident Tickets")

        self.ticket_frame = tk.Frame(parent, bg=BG)
        self.ticket_frame.pack(fill="both", expand=True)
        self._refresh_tickets()

    def _build_right(self, parent):
        # ── Step pipeline row ──────────────────────────────────
        steps_row = tk.Frame(parent, bg=BG)
        steps_row.pack(fill="x", pady=(0, 10))

        self.step_labels = {}
        steps = [
            ("1", "Triage",    "classify"),
            ("2", "Diagnose",  "health · logs · deploy"),
            ("3", "Remediate", "fix action"),
            ("4", "Notify",    "slack · ticket"),
            ("5", "Report",    "post-mortem"),
        ]
        for i, (num, title, sub) in enumerate(steps):
            frame = tk.Frame(steps_row, bg=BG2, padx=10, pady=8)
            frame.pack(side="left", fill="x", expand=True, padx=(0 if i == 0 else 4, 0))

            tk.Label(frame, text=f"Step {num}", font=("Segoe UI", 7),
                     bg=BG2, fg=TEXT2).pack(anchor="w")
            lbl = tk.Label(frame, text=title, font=("Segoe UI", 9, "bold"),
                           bg=BG2, fg=TEXT2)
            lbl.pack(anchor="w")
            tk.Label(frame, text=sub, font=("Segoe UI", 7),
                     bg=BG2, fg=TEXT2).pack(anchor="w")

            self.step_labels[num] = (frame, lbl)

        # ── Tool calls live feed ───────────────────────────────
        self._section_label(parent, "Live Agent Activity")

        self.activity_box = scrolledtext.ScrolledText(
            parent, height=10, bg=BG2, fg=TEXT,
            font=("Cascadia Code", 9) if self._font_exists("Cascadia Code")
                 else ("Courier New", 9),
            relief="flat", bd=0, padx=12, pady=10,
            wrap="word", state="disabled",
            highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=BORDER,
        )
        self.activity_box.pack(fill="both", expand=True, pady=(0, 8))

        # tag colours
        self.activity_box.tag_config("tool",    foreground=ACCENT)
        self.activity_box.tag_config("result",  foreground=ACCENT2)
        self.activity_box.tag_config("warn",    foreground=WARNING)
        self.activity_box.tag_config("error",   foreground=DANGER)
        self.activity_box.tag_config("dim",     foreground=TEXT2)
        self.activity_box.tag_config("heading", foreground=TEXT, font=(
            ("Cascadia Code", 9, "bold") if self._font_exists("Cascadia Code")
            else ("Courier New", 9, "bold")))

        # ── Final report ───────────────────────────────────────
        self._section_label(parent, "Final Report")

        self.report_box = scrolledtext.ScrolledText(
            parent, height=9, bg=BG2, fg=TEXT,
            font=("Segoe UI", 9),
            relief="flat", bd=0, padx=12, pady=10,
            wrap="word", state="disabled",
            highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=BORDER,
        )
        self.report_box.pack(fill="both", expand=True)

    # ── Helpers ────────────────────────────────────────────────
    def _section_label(self, parent, text):
        tk.Label(parent, text=text.upper(), font=("Segoe UI", 7, "bold"),
                 bg=BG, fg=TEXT2, anchor="w").pack(fill="x", pady=(0, 4))

    def _font_exists(self, name):
        try:
            tk.font.Font(family=name)
            return True
        except Exception:
            return False

    def _clear_placeholder(self, event):
        if self.alert_text.get("1.0", "end-1c") == "Type your alert here...":
            self.alert_text.delete("1.0", "end")
            self.alert_text.config(fg=TEXT)

    def _restore_placeholder(self, event):
        if not self.alert_text.get("1.0", "end-1c").strip():
            self.alert_text.insert("1.0", "Type your alert here...")
            self.alert_text.config(fg=TEXT2)

    def _load_sample(self, alert):
        self.alert_text.config(fg=TEXT)
        self.alert_text.delete("1.0", "end")
        self.alert_text.insert("1.0", alert)

    def _set_status(self, text, color=TEXT2):
        self.status_label.config(text=text, fg=color)
        self.status_dot.config(fg=color)

    def _highlight_step(self, step_num, active=True):
        frame, lbl = self.step_labels[step_num]
        if active:
            frame.config(bg=BG3, highlightbackground=ACCENT,
                         highlightthickness=1)
            lbl.config(fg=ACCENT, bg=BG3)
        else:
            frame.config(bg=BG2)
            lbl.config(fg=TEXT, bg=BG2)

    def _reset_steps(self):
        for num in self.step_labels:
            frame, lbl = self.step_labels[num]
            frame.config(bg=BG2)
            lbl.config(fg=TEXT2, bg=BG2)

    def _complete_step(self, step_num):
        frame, lbl = self.step_labels[step_num]
        frame.config(bg=BG2)
        lbl.config(fg=SUCCESS, bg=BG2)

    # ── Activity log helpers ───────────────────────────────────
    def _log(self, text, tag="dim"):
        self.activity_box.config(state="normal")
        ts = datetime.now().strftime("%H:%M:%S")
        self.activity_box.insert("end", f"[{ts}] ", "dim")
        self.activity_box.insert("end", text + "\n", tag)
        self.activity_box.see("end")
        self.activity_box.config(state="disabled")

    def _log_clear(self):
        self.activity_box.config(state="normal")
        self.activity_box.delete("1.0", "end")
        self.activity_box.config(state="disabled")

    def _set_report(self, text):
        self.report_box.config(state="normal")
        self.report_box.delete("1.0", "end")
        self.report_box.insert("1.0", text)
        self.report_box.config(state="disabled")

    # ── Ticket panel ───────────────────────────────────────────
    def _refresh_tickets(self):
        for w in self.ticket_frame.winfo_children():
            w.destroy()

        tickets = []
        if os.path.exists(LOG_FILE):
            try:
                with open(LOG_FILE) as f:
                    tickets = json.load(f)
            except Exception:
                pass

        if not tickets:
            tk.Label(self.ticket_frame, text="No tickets yet",
                     font=("Segoe UI", 8), bg=BG, fg=TEXT2).pack(anchor="w")
            return

        for t in reversed(tickets[-6:]):
            sev   = t.get("severity", "P4")
            color = SEVERITY_COLORS.get(sev, TEXT2)
            row   = tk.Frame(self.ticket_frame, bg=BG3, pady=5, padx=8)
            row.pack(fill="x", pady=2)

            tk.Label(row, text=sev, font=("Segoe UI", 7, "bold"),
                     bg=BG3, fg=color).pack(side="left")
            title = t.get("title", "Incident")[:38]
            tk.Label(row, text=title, font=("Segoe UI", 8),
                     bg=BG3, fg=TEXT).pack(side="left", padx=6)
            tid = t.get("ticket_id", "")[-8:]
            tk.Label(row, text=tid, font=("Segoe UI", 7),
                     bg=BG3, fg=TEXT2).pack(side="right")

    # ── Agent initialisation ───────────────────────────────────
    def _init_agent(self):
        def _init():
            try:
                self._set_status("Loading plugins...", WARNING)
                self.kernel = Kernel()
                self.kernel.add_plugin(TriagePlugin(),       plugin_name="Triage")
                self.kernel.add_plugin(DiagnosticsPlugin(),  plugin_name="Diagnostics")
                self.kernel.add_plugin(RemediationPlugin(),  plugin_name="Remediation")
                self.kernel.add_plugin(NotificationPlugin(), plugin_name="Notification")
                self.tool_declarations, self.tool_map = build_tool_registry(self.kernel)

                self.model = genai.GenerativeModel(
                    model_name=MODEL,
                    system_instruction=SYSTEM_PROMPT,
                    tools=[{"function_declarations": self.tool_declarations}],
                )
                self.root.after(0, lambda: self._set_status("Ready", SUCCESS))
                self.root.after(0, lambda: self.submit_btn.config(state="normal"))
            except Exception as e:
                self.root.after(0, lambda: self._set_status(f"Init error: {e}", DANGER))

        self.submit_btn.config(state="disabled")
        threading.Thread(target=_init, daemon=True).start()

    # ── Submit handler ─────────────────────────────────────────
    def _on_submit(self):
        alert = self.alert_text.get("1.0", "end-1c").strip()
        if not alert or alert == "Type your alert here...":
            self._log("Please enter an alert first.", "warn")
            return
        if self.running:
            return

        self.running = True
        self.submit_btn.config(state="disabled", text="⏳  Running...")
        self._log_clear()
        self._reset_steps()
        self._set_report("")
        self._set_status("Agent running...", ACCENT)

        threading.Thread(
            target=self._run_agent_thread, args=(alert,), daemon=True
        ).start()

    # ── Agent thread ───────────────────────────────────────────
    def _run_agent_thread(self, alert):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._run_agent(alert))
        finally:
            loop.close()
            self.running = False
            self.root.after(0, self._on_agent_done)

    async def _run_agent(self, alert):
        self._ui_log(f"Alert received: {alert[:80]}...", "heading")
        self._ui_log("Starting incident response loop...", "dim")

        chat    = self.model.start_chat()
        message = (f"New incident alert:\n\n{alert}\n\n"
                   "Handle end-to-end using all available tools. "
                   "Call each tool only once.")

        # Step detection maps tool name → step number
        step_map = {
            "Triage_classify_alert":              "1",
            "Diagnostics_check_service_health":   "2",
            "Diagnostics_fetch_recent_logs":      "2",
            "Diagnostics_check_recent_deployments": "2",
            "Remediation_restart_service":        "3",
            "Remediation_rollback_deployment":    "3",
            "Remediation_scale_service":          "3",
            "Remediation_increase_connection_pool": "3",
            "Notification_send_slack_alert":      "4",
            "Notification_create_incident_ticket": "4",
            "Notification_send_post_mortem_report": "5",
        }
        completed_steps = set()

        max_steps = 20
        for _ in range(max_steps):
            try:
                response = send_with_retry(chat, message)
            except RateLimitError as e:
                self._ui_log(f"Rate limit — waiting {e.wait_seconds}s...", "warn")
                for remaining in range(e.wait_seconds, 0, -5):
                    self._ui_log(f"  Retrying in {remaining}s...", "dim")
                    await asyncio.sleep(5)
                self._ui_log("Retrying now...", "dim")
                try:
                    response = send_with_retry(chat, message)
                except Exception as ex:
                    self._ui_log(f"Error: {ex}", "error")
                    break
            except Exception as e:
                self._ui_log(f"Error: {e}", "error")
                break

            candidate     = response.candidates[0]
            tool_calls    = False
            tool_results  = []

            for part in candidate.content.parts:
                if hasattr(part, "function_call") and part.function_call.name:
                    tool_calls = True
                    fn_name = part.function_call.name
                    fn_args = dict(part.function_call.args)

                    # Highlight the active step
                    step = step_map.get(fn_name)
                    if step:
                        self.root.after(0, lambda s=step: self._highlight_step(s))

                    self._ui_log(f"🔧 {fn_name}", "tool")
                    if fn_args:
                        for k, v in fn_args.items():
                            self._ui_log(f"   {k}: {str(v)[:60]}", "dim")

                    # Execute tool
                    if fn_name in self.tool_map:
                        try:
                            result = await self.kernel.invoke(
                                self.tool_map[fn_name], **fn_args
                            )
                            result_str = str(result)
                        except Exception as e:
                            result_str = f"Error: {e}"
                    else:
                        result_str = f"Tool not found: {fn_name}"

                    self._ui_log(f"   ✓ {result_str[:90]}", "result")

                    # Mark step complete
                    if step and step not in completed_steps:
                        completed_steps.add(step)
                        self.root.after(50, lambda s=step: self._complete_step(s))

                    tool_results.append(
                        genai.protos.Part(
                            function_response=genai.protos.FunctionResponse(
                                name=fn_name,
                                response={"result": result_str}
                            )
                        )
                    )

            if tool_calls and tool_results:
                message = genai.protos.Content(role="user", parts=tool_results)
                continue

            # Final text response
            final = "".join(
                p.text for p in candidate.content.parts
                if hasattr(p, "text") and p.text
            )
            if final:
                self._ui_log("Agent completed response.", "result")
                self.root.after(0, lambda t=final: self._set_report(t))
                self.root.after(100, self._refresh_tickets)
            break

    def _ui_log(self, text, tag="dim"):
        self.root.after(0, lambda t=text, tg=tag: self._log(t, tg))

    def _on_agent_done(self):
        self.submit_btn.config(state="normal", text="▶  Run Agent")
        self._set_status("Ready", SUCCESS)
        self._refresh_tickets()


# ══════════════════════════════════════════════════════════════
#  Entry point
# ══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    root = tk.Tk()
    try:
        import tkinter.font as tkfont
        tkfont.Font(family="Segoe UI", size=10)
    except Exception:
        pass
    app = IncidentResponseApp(root)
    root.mainloop()