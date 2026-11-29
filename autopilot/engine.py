import asyncio
import re
import threading

from . import actions
from .models import LABELS, Plan, redact
from .providers import Gateway, ProviderError
from .storage import encode, uid, utc


def local_plan(prompt, attachment):
    lower = prompt.lower()
    generated = []

    def use(tool, **params):
        generated.append({"tool": tool, **params})

    if attachment:
        use("review_file", attachment=attachment)
    address = re.search(r"https://github\.com/[\w.-]+/[\w.-]+/?(?:[?#][^\s]*)?", prompt, re.I)
    if re.search(r"\b(clone|download|checkout|check out)\b", lower) or (address and "install" in lower):
        if not address:
            raise ValueError("Add the public GitHub repository URL, including its owner and repository name.")
        use("clone_repository", repository=address.group().rstrip("."))
    if re.search(r"\b(organize|sort|tidy)\b", lower) and ("inbox" in lower or "files" in lower):
        use("inspect_inbox")
        use("organize_inbox")
    elif "duplicate" in lower or re.search(r"\b(inspect|check|review|list|show)\b.*\binbox\b", lower):
        use("inspect_inbox")
    if re.search(r"\binstall\b", lower) and "https://" not in lower:
        package = next((value for text, value in (
            ("vscode", "vscode"), ("visual studio code", "vscode"), ("winscp", "winscp"),
            ("python", "python"), ("node", "node"), ("git", "git"),
        ) if re.search(r"\b" + text + r"\b", lower)), None)
        if not package:
            raise ValueError("The local catalog can install Git, Python 3.12, Node.js LTS, WinSCP or VS Code.")
        use("install_package", package=package)
    if "practice form" in lower and re.search(r"\b(fill|complete|enter|try)\b", lower):
        fields = {name: match.group(1) for name in ("name", "subject", "message")
                  if (match := re.search(r"\b" + name + r'\s*=\s*"([^"]{1,900})"', prompt, re.I))}
        use("fill_form", **fields)
    if "note" in lower and re.search(r"\b(open|write|create|save)\b", lower):
        extracted = re.search(r'\bnote\s+"([^"]{1,80})"\s*:\s*(.+)', prompt, re.I | re.S)
        if extracted:
            use("open_note", title=extracted.group(1), text=extracted.group(2))
        else:
            use("open_note", title="AutoPilot scratchpad", text="A scratchpad created by AutoPilot AI.")
    if re.search(r"\b(run|execute|verify|try)\b", lower) and re.search(r"\b(subnet|calculator|fixture)\b", lower):
        choice = "calculator" if "calculator" in lower else "fixture_tests" if "fixture" in lower else "subnet"
        use("run_program", exercise=choice)
    if re.search(r"\b(computer|diagnostics?|system health|port\s+[0-9]+|installed tools|tool versions)\b", lower):
        port = re.search(r"\bport\s+([0-9]{1,6})\b", lower)
        use("inspect_system", **({"port": int(port.group(1))} if port else {}))
    if not generated:
        raise ValueError("Try checking the computer, organizing Inbox, cloning a public GitHub repo, filling the practice form, or running the subnet exercise.")
    names = {
        "inspect_system": "Computer diagnostics", "inspect_inbox": "Inbox inspection", "organize_inbox": "Inbox organization",
        "clone_repository": "GitHub checkout", "review_file": "Local document review", "run_program": "Python exercise",
        "fill_form": "Practice form", "open_note": "Windows scratchpad", "install_package": "Software installation",
    }
    key = generated[-1]["tool"] if len(generated) <= 2 else generated[0]["tool"]
    return Plan.model_validate({"title": names[key] if len(generated) <= 2 else "Desktop workflow", "steps": generated})


class Engine:
    def __init__(self, store, origin):
        self.store = store
        self.origin = origin
        self.gateway = Gateway(store)
        self.running = None
        self.active_id = None
        self.resume = asyncio.Event()
        self.cancel = threading.Event()
        self.in_thread = False

    def log(self, identifier, event_type, message, details=None):
        self.store.event(identifier, event_type, message, details or {})

    def task(self, identifier):
        entry = self.store.task(identifier)
        if not entry:
            raise LookupError("Task not found.")
        entry["events"] = self.store.events(identifier)
        return entry

    def create(self, plan, mode, prompt, source, usage=None, explanation=None):
        if mode == "observe" and not plan.read_only:
            raise ValueError("Observe mode is read-only. Select Assisted to review and run these changes.")
        identifier = uid()
        self.store.write(
            "INSERT INTO tasks (id,title,prompt,plan,digest,mode,source,usage,state,created) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (identifier, plan.title, prompt, encode(plan.model_dump(mode="json")), plan.digest, mode, source,
             encode(usage) if usage else None, "review", utc()),
        )
        self.log(identifier, "planned", "Plan ready for review.", {"steps": len(plan.steps), "source": source})
        if explanation:
            self.log(identifier, "observed", explanation)
        return self.task(identifier)

    async def plan(self, request):
        prompt = redact(request.prompt, 1800)
        if request.attachment:
            if not self.store.query("SELECT id FROM attachments WHERE id=?", (request.attachment,), one=True):
                raise ValueError("The requested attachment is unavailable.")
            plan = local_plan(prompt, request.attachment)
            return self.create(plan, request.mode, prompt, "local", explanation="Attachment content stayed on this computer.")
        provider = self.gateway.route(request.provider, request.route, request.use_cloud)
        if provider:
            try:
                plan, usage = await self.gateway.plan(provider, prompt)
            except (ProviderError, TimeoutError) as exception:
                detail = str(exception) or "The provider timed out."
                try:
                    plan = local_plan(prompt, None)
                except ValueError as exc:
                    raise ValueError(detail + " " + str(exc)) from exc
                return self.create(plan, request.mode, prompt, "local", explanation=detail + " Used the built-in planner.")
            if any(step.tool == "review_file" for step in plan.steps):
                raise ValueError("Attach a file directly before requesting document review.")
            # Model output remains data and reaches execution only after approval.
            return self.create(plan, request.mode, prompt, provider["id"], usage)
        plan = local_plan(prompt, None)
        explanation = None
        if any(step.tool == "clone_repository" for step in plan.steps) and re.search(r"\b(install|setup|build|launch)\b", prompt, re.I):
            explanation = "This plan checks out the repository and inspects root files. Running project installation or build scripts requires separate review and isolation."
        return self.create(plan, request.mode, prompt, "local", explanation=explanation)

    def start(self, identifier, digest, trusted=False):
        entry = self.task(identifier)
        if entry["state"] != "review" or entry["digest"] != digest:
            raise ValueError("The plan changed or is no longer waiting for approval.")
        if self.running and not self.running.done():
            raise ValueError("One task is already active. Stop it or wait for it to finish.")
        plan = Plan.model_validate(entry["plan"])
        if plan.digest != digest or (trusted and not plan.read_only):
            raise ValueError("The plan did not pass the approval check.")
        self.resume.set()
        self.cancel.clear()
        self.active_id = identifier
        self.store.write("UPDATE tasks SET state='running',started=? WHERE id=?", (utc(), identifier))
        self.log(identifier, "authorized", "Started from a trusted read-only workflow." if trusted else "Approved the reviewed plan.",
                 {"digest": digest})
        self.running = asyncio.create_task(self.execute(identifier, plan))
        return self.task(identifier)

    async def execute(self, identifier, plan):
        try:
            for index, step in enumerate(plan.steps, 1):
                await self.resume.wait()
                if self.cancel.is_set():
                    raise asyncio.CancelledError
                self.log(identifier, "step", LABELS[step.tool], {"step": index, "tool": step.tool})

                def log(kind, message, details):
                    self.log(identifier, kind, message, details)

                if step.tool == "organize_inbox":
                    self.in_thread = True
                    try:
                        message, details = await asyncio.to_thread(actions.organize_inbox, self.store, log, self.cancel)
                    finally:
                        self.in_thread = False
                else:
                    message, details = await actions.execute(self.store, self.origin, identifier, step, log)
                self.log(identifier, "verified", message, {"step": index, **details})
                if self.cancel.is_set():
                    raise asyncio.CancelledError
            self.finish(identifier, "completed", "All planned steps finished and reported their results.")
        except asyncio.CancelledError:
            self.finish(identifier, "stopped", "Stopped execution. Completed actions remain in this run's history.")
        except (actions.ActionError, OSError, ValueError) as exc:
            self.finish(identifier, "failed", "Execution stopped after a tool error.", redact(str(exc), 750))
        except Exception:
            self.finish(identifier, "failed", "Execution stopped after an unexpected tool error.", "Inspect local companion logs.")
            import logging
            logging.exception("Action failed in run %s", identifier)
        finally:
            self.active_id = None

    def finish(self, identifier, state, message, error=None):
        self.store.write("UPDATE tasks SET state=?,ended=?,error=? WHERE id=?", (state, utc(), error, identifier))
        self.log(identifier, state, message, {"error": error} if error else {})

    def control(self, identifier, action):
        entry = self.task(identifier)
        state = entry["state"]
        if action == "stop" and state == "review":
            self.finish(identifier, "stopped", "Discarded the pending plan.")
            return self.task(identifier)
        if identifier != self.active_id or not self.running or self.running.done():
            raise ValueError("This task is no longer running.")
        if action == "pause" and state == "running":
            self.resume.clear()
            self.store.write("UPDATE tasks SET state='paused' WHERE id=?", (identifier,))
            self.log(identifier, "paused", "Paused before the next step. An in-flight action may finish.")
        elif action == "resume" and state == "paused":
            self.resume.set()
            self.store.write("UPDATE tasks SET state='running' WHERE id=?", (identifier,))
            self.log(identifier, "resumed", "Resumed execution.")
        elif action == "stop" and state in {"running", "paused"}:
            self.cancel.set()
            self.resume.set()
            self.log(identifier, "observed", "Stop requested.")
            # Let an atomic file move finish and record its result before reporting a stop.
            if not self.in_thread and any(event["type"] == "step" for event in entry["events"]):
                self.running.cancel()
        else:
            raise ValueError("This control is unavailable in the current state.")
        return self.task(identifier)

    def save_workflow(self, entry, name):
        if entry["state"] != "completed":
            raise ValueError("Save a workflow after its run completes.")
        identifier = uid()
        self.store.write("INSERT INTO workflows VALUES(?,?,?,?,?)",
                         (identifier, redact(name, 80), encode(entry["plan"]), 0, utc()))
        return self.store.workflow(identifier)

    def edit_workflow(self, identifier, update):
        workflow = self.store.workflow(identifier)
        if not workflow:
            raise LookupError("Workflow not found.")
        items = workflow["plan"]["steps"]
        if sorted(update.order) != list(range(len(items))):
            raise ValueError("List each step exactly once.")
        plan = Plan.model_validate({"title": update.name, "steps": [items[i] for i in update.order]})
        if update.trusted and not plan.read_only:
            raise ValueError("Only read-only workflows can be trusted.")
        self.store.write("UPDATE workflows SET name=?,plan=?,trusted=? WHERE id=?",
                         (redact(update.name, 80), encode(plan.model_dump(mode="json")), int(update.trusted), identifier))
        return self.store.workflow(identifier)

    def replay(self, identifier, trusted):
        item = self.store.workflow(identifier)
        if not item:
            raise LookupError("Workflow not found.")
        if trusted and not item["trusted"]:
            raise ValueError("Approve this read-only workflow in the workflow editor first.")
        plan = Plan.model_validate(item["plan"])
        entry = self.create(plan, "trusted" if trusted else "assisted", f"Workflow: {item['name']}", "workflow")
        return self.start(entry["id"], entry["digest"], True) if trusted else entry
