from hashlib import sha256
from typing import Annotated, Literal
from urllib.parse import urlsplit
import json
import re

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Text = Annotated[str, StringConstraints(min_length=1, max_length=1800)]
Label = Annotated[str, StringConstraints(min_length=1, max_length=80)]
Mode = Literal["observe", "assisted", "trusted"]
Route = Literal["auto", "turbo", "balanced", "deep", "economy", "private"]


class InspectSystem(Record):
    tool: Literal["inspect_system"]
    port: int | None = Field(None, ge=1, le=65535)


class InspectInbox(Record):
    tool: Literal["inspect_inbox"]


class OrganizeInbox(Record):
    tool: Literal["organize_inbox"]


class CloneRepository(Record):
    tool: Literal["clone_repository"]
    repository: str = Field(max_length=300)

    @field_validator("repository")
    @classmethod
    def check_repository(cls, value: str):
        parsed = urlsplit(value)
        if parsed.scheme != "https" or parsed.netloc.lower() != "github.com" or parsed.query or parsed.fragment:
            raise ValueError("Use the HTTPS address of a public GitHub repository.")
        path = parsed.path.rstrip("/").removesuffix(".git")
        if not re.fullmatch(r"/[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", path):
            raise ValueError("Enter one GitHub owner and repository.")
        if path.rsplit("/", 1)[-1] in {".", ".."}:
            raise ValueError("Use a repository name.")
        return "https://github.com" + path


class ReviewFile(Record):
    tool: Literal["review_file"]
    attachment: str = Field(pattern=r"^[0-9a-f]{32}$")


class RunProgram(Record):
    tool: Literal["run_program"]
    exercise: Literal["subnet", "calculator", "fixture_tests"] = "subnet"


class FillForm(Record):
    tool: Literal["fill_form"]
    name: Label = "Alex Morgan"
    subject: Label = "Lab practice"
    message: Text = "Please review the attached exercise before the next session."


class OpenNote(Record):
    tool: Literal["open_note"]
    title: Label
    text: Text


class CheckPackage(Record):
    tool: Literal["install_package"]
    package: Literal["git", "python", "node", "winscp", "vscode"]


Step = Annotated[
    InspectSystem | InspectInbox | OrganizeInbox | CloneRepository | ReviewFile |
    RunProgram | FillForm | OpenNote | CheckPackage,
    Field(discriminator="tool"),
]

READ_ONLY = {"inspect_system", "inspect_inbox", "review_file", "run_program"}
LABELS = {
    "inspect_system": "Check local tools and system health",
    "inspect_inbox": "Check inbox files and duplicates",
    "organize_inbox": "Move files into type folders",
    "clone_repository": "Clone and inspect a public GitHub repository",
    "review_file": "Read a selected document locally",
    "run_program": "Run a built-in Python program and verify its result",
    "fill_form": "Fill fields on the isolated browser form",
    "open_note": "Save and open a note in Windows Notepad",
    "install_package": "Check or install a catalog package with WinGet",
}
SCOPES = {
    "inspect_system": "Read system metrics and installed tool versions.",
    "inspect_inbox": "Read file types and hashes inside the managed Inbox.",
    "organize_inbox": "Move files inside the managed Inbox. No overwrites. Supports Undo.",
    "clone_repository": "Connect to GitHub and write a checkout in the managed Projects folder.",
    "review_file": "Read the selected imported file on this computer.",
    "run_program": "Execute a built-in program in a separate process with a time limit.",
    "fill_form": "Fill the built-in form in a fresh browser profile and save a screenshot locally.",
    "open_note": "Write a new file in Notes and open it in Windows Notepad.",
    "install_package": "Run WinGet for a fixed package ID. Windows may prompt for approval.",
}


class Plan(Record):
    title: Label
    steps: list[Step] = Field(min_length=1, max_length=6)

    @property
    def digest(self):
        data = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return sha256(data.encode()).hexdigest()

    @property
    def read_only(self):
        return all(step.tool in READ_ONLY for step in self.steps)


class CreateTask(Record):
    prompt: Text
    mode: Mode = "assisted"
    route: Route = "auto"
    provider: str = Field(default="auto", max_length=40)
    use_cloud: bool = False
    attachment: str | None = Field(None, pattern=r"^[0-9a-f]{32}$")


class Approve(Record):
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class ChangeState(Record):
    action: Literal["pause", "resume", "stop"]


class ProviderConfig(Record):
    model: str = Field(default="", max_length=300)
    endpoint: str = Field(default="", max_length=240)
    api_key: str | None = Field(None, min_length=1, max_length=700)
    clear_key: bool = False
    enabled: bool = True
    preference: Literal["general", "fast", "deep", "economy"] = "general"
    input_price: float | None = Field(None, ge=0, le=5000)
    output_price: float | None = Field(None, ge=0, le=5000)
    region: str = Field(default="us-east-1", pattern=r"^[a-z]{2}(?:-[a-z0-9]+){1,4}-[0-9]$")


class WorkflowInput(Record):
    task_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    name: Label


class WorkflowUpdate(Record):
    name: Label
    order: list[int] = Field(min_length=1, max_length=6)
    trusted: bool = False


class WorkflowRun(Record):
    trusted: bool = False


class Bootstrap(Record):
    ticket: str = Field(pattern=r"^[A-Za-z0-9_-]{36,88}$")


class Note(Record):
    title: Label
    text: Text


SECRET_PATTERN = re.compile(
    r"(?i)(?:Bearer\s+\S+|(?:sk-(?:proj-|ant-)?[a-zA-Z0-9_-]{12,}|gh[pousr]_[a-zA-Z0-9]{20,}|"
    r"AIza[a-zA-Z0-9_-]{25,}|AKIA[A-Z0-9]{16})|(?:api[_ -]?key|password|secret|token)\s*[:=]\s*\S+)"
)


def redact(value: str, limit: int = 1000):
    return SECRET_PATTERN.sub("[redacted]", value).replace("\x00", "")[:limit]
