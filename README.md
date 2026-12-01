<!-- readme-polish:start -->
<p align="center">
  <img src="assets/readme-polish-banner.svg" alt="Animated autopilot-ai project banner" width="100%">
</p>
<p align="center">
  <a href="https://github.com/Vignesh1231234/autopilot-ai"><img alt="GitHub repo" src="https://img.shields.io/badge/GitHub-Vignesh1231234%2Fautopilot--ai-181717?style=for-the-badge&logo=github"></a>
  <a href="https://github.com/Vignesh1231234/autopilot-ai"><img alt="Default branch" src="https://img.shields.io/badge/branch-main-2ea44f?style=for-the-badge&logo=git&logoColor=white"></a>
  <a href="https://github.com/Vignesh1231234/autopilot-ai"><img alt="Top language" src="https://img.shields.io/github/languages/top/Vignesh1231234/autopilot-ai?style=for-the-badge"></a>
  <a href="https://github.com/Vignesh1231234/autopilot-ai/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/Vignesh1231234/autopilot-ai?style=for-the-badge&logo=github"></a>
  <a href="https://github.com/Vignesh1231234/autopilot-ai/forks"><img alt="Forks" src="https://img.shields.io/github/forks/Vignesh1231234/autopilot-ai?style=for-the-badge&logo=github"></a>
  <a href="https://github.com/Vignesh1231234/autopilot-ai/issues"><img alt="Issues" src="https://img.shields.io/github/issues/Vignesh1231234/autopilot-ai?style=for-the-badge&logo=github"></a>
  <a href="https://github.com/Vignesh1231234/autopilot-ai/commits"><img alt="Last commit" src="https://img.shields.io/github/last-commit/Vignesh1231234/autopilot-ai?style=for-the-badge&logo=github"></a>
  <a href="https://github.com/Vignesh1231234/autopilot-ai/blob/main/LICENSE"><img alt="License" src="https://img.shields.io/github/license/Vignesh1231234/autopilot-ai?style=for-the-badge"></a>
</p>

## 🎬 Project showcase

_No project photos/videos found in this repo yet. Add real screenshots or a short recording here when available._

<!-- readme-polish:end -->

<p align="center"><img src="web/public/mark.svg" width="80" height="80" alt="AutoPilot AI emblem"></p>

<h1 align="center">AutoPilot AI</h1>

<p align="center"><strong>Stop clicking. Start commanding.</strong></p>
<p align="center">A Windows desktop companion that turns a plain-English request into a reviewable plan, runs approved actions, and shows the evidence.</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#what-you-can-run">Example tasks</a> ·
  <a href="#gallery">Gallery</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="LICENSE">MIT License</a>
</p>

<p align="center">
  <img src="docs/screenshots/autopilot-demo.gif" width="920" alt="AutoPilot AI walkthrough showing the moving 3D intro, approval of a Python subnet plan, and the verified 192.168.10.0/24 result">
</p>

The animation was captured from a real run. The companion waited for approval, started a Python process, and checked that it returned `192.168.10.0/24`. [View the still screenshots](#gallery)

## Quick start

Use **Windows 11**, **Python 3.12**, and **Node.js 24**. Git enables repository checkout, WinGet enables catalog package tasks, and Microsoft Edge powers the isolated browser exercise.

```powershell
git clone https://github.com/Vignesh1231234/autopilot-ai.git
cd autopilot-ai
.\start.cmd
```

The launcher installs the app dependencies, builds the frontend, and opens an authenticated browser tab. The control room is available at [127.0.0.1:8788](http://127.0.0.1:8788/) while the companion is running. The built-in planner works without a model account or API key.

To see your first result, enter **Run the subnet exercise**, select **Build plan**, then **Approve and run**. Expand **View evidence** in Activity to see the actual output. Press **Ctrl+K** to find actions and pages.

<details>
<summary>Starting the companion for troubleshooting</summary>

Run `.\start.cmd --serve` to keep logs in the foreground. Set `AUTOPILOT_DATA_DIR` before launching to use a separate data directory. The default is `.autopilot/` inside the checkout. See the [architecture guide](docs/ARCHITECTURE.md) for the API and the container setup.

</details>

## What you can run

| Paste into Mission control | What you can verify |
| --- | --- |
| `Check my computer and run the subnet exercise` | Measured CPU, memory and disk usage, installed tool versions, and a real Python result. |
| `Clone https://github.com/octocat/Hello-World` | A checked-out Git commit, repository file inventory, and a README excerpt when present. |
| `Organize my Inbox and check duplicates` | File hashes and moves inside the managed Inbox. Undo restores unchanged files when their original destination is free. |
| `Fill the practice form` | Three field values read back from an isolated Edge session, with a screenshot saved to the run. |
| `Open note "Lab notes": Verify the default gateway.` | A new note saved locally and opened with Windows Notepad. |
| `Install Git` | WinGet checks the catalog entry, then verifies an existing installation or installs the approved package. |
| Attach a supported file and enter `Review the selected file` | Locally extracted text from text-based PDF, DOCX, Markdown, TXT, CSV, JSON, or LOG. |

Save a completed run as a reusable workflow. The visual editor lets you reorder steps. A saved read-only workflow can be explicitly authorized for direct replay.

## Gallery

<p align="center">
  <a href="docs/screenshots/control-room.png"><img src="docs/screenshots/control-room.png" width="880" alt="Control room with the verified Python run, execution timeline, and measured Windows resource usage"></a>
</p>

<p align="center"><em>Control room and verification timeline</em></p>

<table>
  <tr>
    <td width="50%">
      <a href="docs/screenshots/welcome.png"><img src="docs/screenshots/welcome.png" alt="WebGL welcome scene with a violet core, orbital rings, and particles"></a>
      <p><strong>3D welcome</strong> · A shader-driven core and a scroll-linked camera.</p>
    </td>
    <td width="50%">
      <a href="docs/screenshots/workflows.png"><img src="docs/screenshots/workflows.png" alt="Workflow editor displaying saved diagnostic steps and their execution order"></a>
      <p><strong>Workflow editor</strong> · Inspect, reorder, and replay real steps.</p>
    </td>
  </tr>
  <tr>
    <td>
      <a href="docs/screenshots/browser-evidence.png"><img src="docs/screenshots/browser-evidence.png" alt="Practice form with three values filled and verified by the isolated browser"></a>
      <p><strong>Browser evidence</strong> · A screenshot generated by an actual form run.</p>
    </td>
    <td align="center">
      <a href="docs/screenshots/mobile.png"><img src="docs/screenshots/mobile.png" width="165" alt="Mobile control room with the static graphics option enabled"></a>
      <p><strong>Mobile layout</strong> · Static graphics and reduced motion are supported.</p>
    </td>
  </tr>
</table>

## Model providers

Pick the built-in planner, a provider, or automatic routing. **Private** mode limits routing to local models. Connect Ollama, LM Studio, or a loopback OpenAI-compatible endpoint under **Model providers**. The gateway was tested locally with Qwen.

Cloud adapters cover OpenAI, Claude, Gemini, OpenRouter, Groq, Cerebras, DeepSeek, Mistral, and Bedrock. Cloud planning is opt-in and requires your own credentials and model access. The dashboard can discover models, report measured response latency and returned token usage, and estimate costs from prices you enter.

## Architecture

```mermaid
flowchart LR
    Prompt["Request"] --> Planner["Built-in planner or configured model"]
    Planner --> Review["Typed plan and human approval"]
    Review --> Runner["FastAPI companion"]
    Runner --> Tools["Python · WinGet · Git · Edge"]
    Runner --> Store[("SQLite and local evidence")]
    Store -->|WebSocket| UI["Next.js activity timeline"]
```

The companion binds to loopback and checks the local session and origin. It verifies the digest of the approved plan before execution. Windows DPAPI protects saved provider keys. Tool outputs and attachments are stored locally, and cloud planning receives the opted-in, redacted prompt.

[Architecture and API](docs/ARCHITECTURE.md) · [Security](SECURITY.md) · [Roadmap](docs/ROADMAP.md)

## Develop and contribute

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm --prefix web run build
.\.venv\Scripts\python.exe tests\browser_smoke.py
```

The browser check uses a temporary companion and tests the real dashboard, approval flow, WebSocket evidence, form filling, workflow editor, and mobile layout. Pass `docs/screenshots` to the browser check to refresh the still gallery.

Bring a reproducible workflow, a failing regression test, or an improvement to the Windows experience. Read the [contribution guide](CONTRIBUTING.md) for tool scope and verification requirements.

<!-- readme-detail:start -->
## 🧩 Detailed project map

<table>
  <tr>
    <td width="42%" align="center">
      <img src="assets/readme-polish-banner.svg" alt="Animated autopilot-ai project banner" width="100%">
    </td>
    <td width="58%" valign="middle">
      <h3>autopilot-ai</h3>
      <p><b>GitHub repo:</b> <a href="https://github.com/Vignesh1231234/autopilot-ai">Vignesh1231234/autopilot-ai</a><br><b>Default branch:</b> <code>main</code></p>
      <p>This section is generated from <b>real repository contents</b>; no fake screenshots, videos, tests, licenses, or commands are added.</p>
    </td>
  </tr>
</table>

### 🔎 What to inspect first

**README files found**
- `README.md`

**Source / docs / asset directories found**
- `docs`
- `tests`
- `assets`

**Build / project manifests found**
- `requirements.txt`
- `Dockerfile`
- `compose.yml`

**License files found**
- `LICENSE`

### 🎬 Photos, videos, and animation

**Generated animation**
- `assets/readme-polish-banner.svg` — GitHub-safe animated SVG banner, with `prefers-reduced-motion` support.

**Real project photos / videos already in the repo** (7 found)
- `docs/screenshots/autopilot-demo.gif`
- `docs/screenshots/browser-evidence.png`
- `docs/screenshots/control-room.png`
- `docs/screenshots/mobile.png`
- `docs/screenshots/welcome.png`
- `docs/screenshots/workflows.png`
- `web/public/mark.svg`

**Rule:** real attached photos/videos are referenced only when present; repos without source media keep a “add real screenshot/recording” note instead of fabricated media.

### 🚀 Review flow

1. Start with this repo's original **README.md** and `docs/`.
2. Inspect the actual source/manifests listed above.
3. Use the repo's own documented install / build / test commands; nothing here invents commands.
4. Check `git diff`, run tests, and review media paths before publishing.

### ✅ Review checklist

- [ ] README stays accurate after adding badges/media/animation
- [ ] No fake screenshots, recordings, CI status, license, or install commands
- [ ] Real photos/videos are committed in-repo and linked with working relative paths
- [ ] Animated SVG is valid XML and respects `prefers-reduced-motion`
- [ ] `git diff --check` is clean
<!-- readme-detail:end -->
