# Architecture and API

AutoPilot serves a statically exported Next.js interface and a FastAPI companion from the same loopback origin. The launcher binds the companion locally and opens a browser with a bootstrap fragment. The UI exchanges the fragment for a time-limited owner cookie and clears it from the address bar.

## Task lifecycle

1. The built-in planner or configured provider returns a typed step list. An attachment triggers local-only planning.
2. The companion validates the tool names, limits, and arguments with Pydantic. In Observe mode it rejects plans that would change state.
3. The user reviews the exact steps and approves the SHA-256 digest. An edited plan always requires a new digest.
4. The executor runs one task at a time. Each step can emit observations and must return evidence before it is logged as verified.
5. Failed steps stop the run with a recorded error. Pause applies between steps. Stop terminates supported subprocesses and waits for an in-flight file move to finish.
6. The authenticated WebSocket streams persisted events. History retains results across restarts. The companion marks interrupted runs stopped at startup.

## API

Mutations require the exact local Origin header. Except for the launcher exchange and health check, all application APIs and evidence require the owner cookie.

| Endpoint | Purpose |
| --- | --- |
| GET /health | Check that the process is ready. |
| POST /api/session | Exchange the local launcher ticket for a session cookie. |
| GET /api/overview and /api/metrics | Read recent tasks, tool scopes, and measured resources. |
| POST /api/tasks | Plan from prompt, permission mode, routing profile, and optional attachment ID. |
| GET /api/tasks/{id} | Read current state and event evidence. |
| POST /api/tasks/{id}/approve | Approve with the reviewed plan digest. |
| POST /api/tasks/{id}/control | Request pause, resume, or stop. |
| POST /api/tasks/{id}/undo | Restore unchanged files moved by the selected run. |
| WS /stream/{id}?after={id} | Read events beginning after the supplied sequence. |
| POST /api/attachment | Upload a supported locally processed file, up to 5 MiB. |
| GET /api/providers and PUT /api/providers/{id} | Read capabilities or update provider settings. |
| POST /api/providers/{id}/check | Check the endpoint and discover model IDs. |
| GET and POST /api/workflows | List workflows or record a completed task. |
| PUT and DELETE /api/workflows/{id} | Edit a workflow or remove it. |
| POST /api/workflows/{id}/run | Create a reviewed run or replay an authorized read-only workflow. |
| GET and POST /api/notes | Search or create local notes. |
| PUT and DELETE /api/notes/{id} | Edit or remove a local note. |
| GET /artifacts/{name} | Retrieve a run's local PNG evidence. |

## Deployment and storage

SQLite stores tasks, approval events, workflows, notes, and provider configuration. Browser evidence and imported files are separate under the owner-controlled data folder. Cloud models receive an opted-in, redacted prompt and the supported action schema. Local attachment content and action outputs remain within the companion.

The primary target is a Windows session running as a normal user. The Docker Compose profile covers the portable UI, document review, diagnostics, browser practice, and managed file operations on Linux. It binds the published host port only to loopback and does not mount host personal directories. Windows Notepad and WinGet actions require the native companion.

To open a Docker Desktop installation from PowerShell after `docker compose up --build -d`, use the following local commands.

```powershell
$autopilotDockerTicket = (docker compose exec -T companion cat /data/bootstrap.key).Trim()
Start-Process ("http://127.0.0.1:8788/#ticket=" + $autopilotDockerTicket)
Remove-Variable autopilotDockerTicket
```

Keep the local data volume private. Docker uses in-memory provider key storage because Windows DPAPI is unavailable inside the Linux container.
