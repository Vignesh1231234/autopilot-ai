import asyncio
import ctypes
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import zipfile
from xml.etree import ElementTree

import psutil

from .models import redact
from .storage import uid


PACKAGES = {
    "git": "Git.Git", "python": "Python.Python.3.12", "node": "OpenJS.NodeJS.LTS",
    "winscp": "WinSCP.WinSCP", "vscode": "Microsoft.VisualStudioCode",
}
BUCKETS = {
    ".txt": "Documents", ".md": "Documents", ".pdf": "Documents", ".docx": "Documents",
    ".csv": "Data", ".xlsx": "Data", ".json": "Data",
    ".png": "Images", ".jpg": "Images", ".jpeg": "Images", ".webp": "Images",
    ".zip": "Archives", ".7z": "Archives",
    ".py": "Code", ".js": "Code", ".ts": "Code",
}
EXERCISES = {
    "subnet": ("import ipaddress; print(ipaddress.ip_network('192.168.10.27/24', strict=False))", "192.168.10.0/24"),
    "calculator": ("print(sum([2, 3, 11]) * 7)", "112"),
    "fixture_tests": ("assert sorted([3, 1, 2]) == [1, 2, 3]; print('Fixture passed')", "Fixture passed"),
}
READ_SUFFIXES = {".txt", ".md", ".csv", ".json", ".log", ".pdf", ".docx"}


class ActionError(RuntimeError):
    pass


def safe_location(root, path):
    root = Path(root)
    path = Path(path)
    current = path
    while True:
        if current.exists() or current.is_symlink():
            info = current.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ActionError("Linked files and redirected folders are outside the workspace policy.")
        if current == root:
            return path
        if current.parent == current:
            raise ActionError("The path is outside the workspace.")
        current = current.parent


def clean_name(name):
    return re.sub(r"[^A-Za-z0-9._ -]", "-", name).strip(". ")[:100] or "File"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unique_target(directory, filename):
    stem, suffix = Path(filename).stem, Path(filename).suffix
    for index in range(1, 1001):
        target = directory / (filename if index == 1 else f"{stem}-{index}{suffix}")
        if not target.exists() and not target.is_symlink():
            return target
    raise ActionError("The destination has too many files with that name.")


def move_new(source, dest):
    # An exclusive move avoids overwriting a file created after the preview.
    if os.name == "nt":
        source.rename(dest)
    else:
        os.link(source, dest, follow_symlinks=False)
        try:
            source.unlink()
        except OSError:
            dest.unlink()
            raise


async def terminate(proc):
    if proc.returncode is not None:
        return
    if os.name == "nt":
        taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
        killer = await asyncio.create_subprocess_exec(str(taskkill), "/PID", str(proc.pid), "/T", "/F",
                                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                      creationflags=subprocess.CREATE_NO_WINDOW)
        await killer.wait()
    else:
        import signal
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if proc.returncode is None:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
    await proc.wait()


async def process(*args, cwd=None, env=None, timeout=20):
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    proc = await asyncio.create_subprocess_exec(
        *map(str, args), cwd=cwd, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **options,
    )

    async def collect():
        tail = b""
        while chunk := await proc.stdout.read(4096):
            tail = (tail + chunk)[-18000:]
        await proc.wait()
        return proc.returncode, tail.decode("utf-8", errors="replace").replace("\x00", "").strip()

    try:
        return await asyncio.wait_for(collect(), timeout)
    except TimeoutError as exc:
        await terminate(proc)
        raise ActionError(f"The tool exceeded its {timeout}-second time limit.") from exc
    except asyncio.CancelledError:
        await terminate(proc)
        raise


def system_metrics():
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(Path.home().anchor)
    return {
        "cpu": psutil.cpu_percent(interval=0.16), "memory": memory.percent, "disk": disk.percent,
        "memory_gb": round(memory.total / 1024**3, 1), "cores": psutil.cpu_count(),
        "os": "Windows" if os.name == "nt" else sys.platform, "python": sys.version.split()[0],
    }


def inbox_files(store):
    base = safe_location(store.workspace, store.workspace / "Inbox")
    return sorted((p for p in base.iterdir() if not p.is_dir() and not p.is_symlink()), key=lambda p: p.name.lower())[:300]


def inspect_inbox(store):
    files = inbox_files(store)
    duplicates = {}
    evidence = []
    remaining = 128 * 1024**2
    for path in files:
        try:
            safe_location(store.workspace, path)
            size = path.stat().st_size
            evidence.append({"file": redact(path.name, 100), "bytes": size, "folder": BUCKETS.get(path.suffix.lower(), "Other")})
            if size <= min(8 * 1024**2, remaining):
                duplicates.setdefault(digest(path), []).append(redact(path.name, 100))
                remaining -= size
        except (OSError, ActionError):
            continue
    groups = [names for names in duplicates.values() if len(names) > 1]
    return f"Inspected {len(evidence)} files and found {len(groups)} duplicate groups among hashed files.", {
        "files": evidence[:50], "duplicates": groups[:30], "limit": "Up to 300 files and 128 MiB hashed; files over 8 MiB are skipped for hashing.",
    }


def organize_inbox(store, log, cancel=None):
    base = safe_location(store.workspace, store.workspace / "Inbox")
    moved = 0
    skipped = []
    for source in inbox_files(store):
        if cancel and cancel.is_set():
            break
        try:
            safe_location(store.workspace, source)
            if source.stat().st_size > 32 * 1024**2:
                skipped.append(redact(source.name, 100))
                continue
            directory = safe_location(store.workspace, base / BUCKETS.get(source.suffix.lower(), "Other"))
            directory.mkdir(exist_ok=True)
            target = unique_target(directory, source.name)
            stamp = digest(source)
            move_new(source, target)
        except (OSError, ActionError):
            skipped.append(redact(source.name, 100))
            continue
        log("moved", "Moved a file inside Inbox.", {
            "from": source.relative_to(base).as_posix(), "to": target.relative_to(base).as_posix(), "sha256": stamp,
        })
        moved += 1
    return f"Moved {moved} files. Skipped {len(skipped)}.", {"moved": moved, "skipped": skipped, "undo": moved > 0}


def undo_inbox(store, events, log):
    base = safe_location(store.workspace, store.workspace / "Inbox")
    count = 0
    kept = 0
    for event in reversed(events):
        if event["type"] != "moved":
            continue
        details = event["details"]
        old = Path(details["from"])
        new = Path(details["to"])
        if len(old.parts) != 1 or len(new.parts) != 2 or ".." in new.parts:
            continue
        try:
            source = safe_location(store.workspace, base / new)
            target = safe_location(store.workspace, base / old)
            if target.exists() or not source.is_file() or source.stat().st_size > 32 * 1024**2 or digest(source) != details["sha256"]:
                kept += 1
                continue
            move_new(source, target)
        except (OSError, ActionError):
            kept += 1
            continue
        count += 1
        log("restored", "Restored a file to Inbox.", {"file": redact(old.name, 100)})
    return count, kept


def read_attachment(store, identifier):
    selected = store.query("SELECT * FROM attachments WHERE id=?", (identifier,), one=True)
    if not selected:
        raise ActionError("The selected attachment is missing. Attach the file again.")
    path = safe_location(store.imports, store.imports / identifier)
    suffix = Path(selected["name"]).suffix.lower()
    limit = 16000
    if suffix == ".pdf":
        from pypdf import PdfReader
        try:
            with path.open("rb") as raw:
                pdf = PdfReader(raw)
                if pdf.is_encrypted:
                    raise ActionError("Open and export an unencrypted copy of the PDF.")
                chunks = [(page.extract_text() or "")[:1800] for page in pdf.pages[:8]]
            content = "\n".join(chunks)[:limit]
        except ActionError:
            raise
        except Exception as exc:
            raise ActionError("Could not read text from this PDF.") from exc
    elif suffix == ".docx":
        try:
            with zipfile.ZipFile(path) as archive:
                entry = archive.getinfo("word/document.xml")
                if entry.file_size > 2500000:
                    raise ActionError("The expanded document exceeds the local reading limit.")
                root = ElementTree.fromstring(archive.read(entry))
                content = "\n".join(item.text or "" for item in root.iter() if item.tag.endswith("}t"))[:limit]
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
            raise ActionError("Could not read text from this DOCX.") from exc
    else:
        with path.open("rb") as raw:
            content = raw.read(limit).decode("utf-8", errors="replace")
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines:
        raise ActionError("No text was extracted. Scanned images require OCR.")
    outline = [line for line in lines if line.startswith(("#", "- ", "•"))][:12]
    return f"Read {selected['name']} locally.", {
        "file": selected["name"], "sample": redact("\n".join(lines), 1700),
        "outline": [redact(line, 150) for line in outline], "characters": len(content),
    }


async def inspect_system(port):
    metrics = await asyncio.to_thread(system_metrics)
    tools = {}
    for name, flag in (("git", "--version"), ("node", "--version"), ("winget", "--version")):
        executable = shutil.which(name)
        if executable:
            try:
                code, version = await process(executable, flag, timeout=8)
                tools[name] = redact(version, 120) if code == 0 else "Found; version check failed"
            except ActionError:
                tools[name] = "Found; version check timed out"
        else:
            tools[name] = "Not on PATH"
    if port:
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(str(ipaddress.IPv4Address("127.0.0.1")), port), 1)
            writer.close()
            await writer.wait_closed()
            metrics["port"] = f"127.0.0.1:{port} accepted a local connection"
        except (OSError, TimeoutError):
            metrics["port"] = f"No connection to 127.0.0.1:{port}"
    return "Verified local system metrics and checked installed command-line tools.", {"metrics": metrics, "tools": tools}


async def clone(store, repository, log):
    git = shutil.which("git")
    if not git:
        raise ActionError("Git is missing. Run the WinGet Git workflow and retry.")
    root = safe_location(store.workspace, store.workspace / "Projects")
    target = safe_location(store.workspace, root / clean_name(repository.rsplit("/", 1)[-1]))
    if target.exists():
        raise ActionError(f"A project named {target.name} already exists.")
    staging = root / f".clone-{uid()}"
    hooks = safe_location(store.root, store.root / "empty-hooks")
    hooks.mkdir(exist_ok=True)
    commands = [
        git, "-c", f"core.hooksPath={hooks}", "-c", "credential.helper=",
        "-c", "protocol.file.allow=never", "-c", "protocol.ext.allow=never",
        "-c", "http.followRedirects=false",
    ]
    environment = {key: value for key, value in os.environ.items() if not key.upper().startswith(("GIT_", "GH_", "GITHUB_"))}
    environment.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    log("observed", "Cloning from GitHub with an isolated Git configuration.", {"repository": repository})
    try:
        result, output = await process(*commands, "clone", "--depth", "1", "--no-recurse-submodules",
                                       "--no-tags", "--", repository, staging, env=environment, timeout=100)
        if result:
            raise ActionError(f"Git clone failed. {redact(output, 550)}")
        status, commit = await process(*commands, "-C", staging, "rev-parse", "HEAD", env=environment)
        if status or not re.fullmatch(r"[0-9a-f]{40,64}", commit):
            raise ActionError("Git did not report a valid checked-out commit.")
        if target.exists():
            raise ActionError("A folder with this name appeared during the clone.")
        staging.rename(target)
    finally:
        if staging.is_dir():
            await asyncio.to_thread(shutil.rmtree, staging, ignore_errors=True)
    manifests = sorted(p.name for p in target.iterdir() if p.name.lower() in {
        "readme.md", "readme", "package.json", "requirements.txt", "pyproject.toml", "cargo.toml", "go.mod", "dockerfile",
    })
    details = {"commit": commit, "project": target.name, "manifests": manifests}
    readme = next((name for name in manifests if name.lower().startswith("readme")), None)
    if readme:
        try:
            with safe_location(store.workspace, target / readme).open("rb") as source:
                details["readme_sample"] = redact(source.read(4000).decode("utf-8", "replace"), 800)
        except (ActionError, OSError):
            details["readme_sample"] = "README could not be read safely."
    return f"Cloned {target.name} and verified its checked-out commit.", details


async def fill_form(store, origin, task_id, step):
    from playwright.async_api import async_playwright, Error
    screenshot = f"{task_id}-{uid()[:8]}.png"
    page_url = f"{origin}/practice-form/"
    values = {"name": step.name, "subject": step.subject, "message": step.message}
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel="msedge") if os.name == "nt" else await pw.chromium.launch()
            try:
                context = await browser.new_context(viewport={"width": 1000, "height": 660}, service_workers="block")
                async def authorize(route):
                    if route.request.url == page_url and route.request.method == "GET":
                        await route.continue_()
                    else:
                        await route.abort()
                await context.route("**/*", authorize)
                page = await context.new_page()
                await page.goto(page_url, wait_until="domcontentloaded", timeout=10000)
                for name, value in values.items():
                    field = page.locator(f'[name="{name}"]')
                    await field.fill(value, timeout=5000)
                    if await field.input_value() != value:
                        raise ActionError(f"Verification failed for the {name} field.")
                await page.screenshot(path=store.artifacts / screenshot, timeout=10000)
            finally:
                await browser.close()
    except Error as exc:
        raise ActionError("The isolated browser could not complete the practice form. Check that Edge or Playwright Chromium is installed.") from exc
    return "Filled and verified three browser fields and saved a screenshot.", {
        "fields": list(values), "screenshot": screenshot,
    }


async def open_note(store, step):
    if os.name != "nt":
        raise ActionError("Notepad control requires the Windows companion.")
    note_root = safe_location(store.workspace, store.workspace / "Notes")
    target = unique_target(note_root, clean_name(step.title) + ".txt")
    with target.open("x", encoding="utf-8") as stream:
        stream.write(step.text)
    if target.read_text(encoding="utf-8") != step.text:
        raise ActionError("The note failed its read-back verification.")
    shell = ctypes.windll.shell32
    notepad = Path(os.environ["SystemRoot"]) / "System32" / "notepad.exe"
    result = shell.ShellExecuteW(None, "open", str(notepad), f'"{target}"', None, 1)
    if result <= 32:
        raise ActionError(f"The note was saved as {target.name}, but Windows could not open Notepad.")
    return "Saved the note, verified its content, and requested that Windows open Notepad.", {"file": target.name}


async def install(step, log):
    winget = shutil.which("winget")
    if os.name != "nt" or not winget:
        raise ActionError("WinGet must be available on Windows to install a package.")
    package = PACKAGES[step.package]
    arguments = ["--id", package, "--exact", "--source", "winget", "--accept-source-agreements", "--disable-interactivity"]
    check, found = await process(winget, "list", *arguments, timeout=35)
    if check == 0 and package.lower() in found.lower():
        return f"{package} is already installed and was verified by WinGet.", {"package": package, "changed": False}
    log("observed", "WinGet is installing the approved catalog package.", {"package": package})
    result, output = await process(winget, "install", *arguments, "--accept-package-agreements", timeout=300)
    if result:
        raise ActionError(f"WinGet could not install {package}. {redact(output, 400)}")
    result, output = await process(winget, "list", *arguments, timeout=35)
    if result or package.lower() not in output.lower():
        raise ActionError(f"WinGet finished, but the installed package {package} could not be verified.")
    return f"Installed and verified {package} with WinGet.", {"package": package, "changed": True}


async def execute(store, origin, task, step, log):
    match step.tool:
        case "inspect_system":
            return await inspect_system(step.port)
        case "inspect_inbox":
            return await asyncio.to_thread(inspect_inbox, store)
        case "organize_inbox":
            return await asyncio.to_thread(organize_inbox, store, log)
        case "clone_repository":
            return await clone(store, step.repository, log)
        case "review_file":
            return await asyncio.to_thread(read_attachment, store, step.attachment)
        case "run_program":
            script, expected = EXERCISES[step.exercise]
            result, output = await process(sys.executable, "-I", "-S", "-c", script)
            if result or output != expected:
                raise ActionError("The program output did not match its expected result.")
            return "Ran a built-in Python program and verified its output.", {"exercise": step.exercise, "output": output}
        case "fill_form":
            return await fill_form(store, origin, task, step)
        case "open_note":
            return await open_note(store, step)
        case "install_package":
            return await install(step, log)
    raise ActionError("The selected action is unavailable.")
