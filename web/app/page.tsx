"use client";

import dynamic from "next/dynamic";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Activity, ArrowDown, ArrowRight, ArrowUpRight, AudioLines, Check, ChevronDown, ChevronRight, CircleCheck, Command, Cpu, FileText, Fingerprint, FolderGit2, HardDrive, History, Layers3, LayoutDashboard, ListChecks, MemoryStick, Menu, Paperclip, Pause, Play, Radar, ScanLine, Search, ShieldCheck, Sparkles, Square, Terminal, Undo2, X, Zap } from "lucide-react";
import { api, failure, human, timestamp, type Attachment, type EventRow, type Metrics, type Overview, type Provider, type Task } from "./types";

const Core = dynamic(() => import("./core"), { ssr: false, loading: () => <div className="core-fallback" /> });
const Workflows = dynamic(() => import("./panels").then((item) => item.Workflows), { ssr: false });
const Providers = dynamic(() => import("./panels").then((item) => item.Providers), { ssr: false });
const Permissions = dynamic(() => import("./panels").then((item) => item.Permissions), { ssr: false });
const Notes = dynamic(() => import("./panels").then((item) => item.Notes), { ssr: false });

const sections = [
  { id: "control", name: "Control room", icon: LayoutDashboard, description: "Give your desktop a task. Review the plan, then watch it run." },
  { id: "workflows", name: "Workflows", icon: Layers3, description: "Save successful runs and reuse their verified steps." },
  { id: "history", name: "Run history", icon: History, description: "Review the actions, outputs, and evidence from past runs." },
  { id: "providers", name: "Model providers", icon: Cpu, description: "Connect AI models, verify availability, and set routing preferences." },
  { id: "notes", name: "Notes", icon: FileText, description: "Keep searchable notes on this computer." },
  { id: "permissions", name: "Permissions", icon: ShieldCheck, description: "Review tool access, approval rules, and graphics preferences." },
] as const;
type View = typeof sections[number]["id"];

const quick = [
  { title: "Check computer", text: "Inspect installed tools", icon: Radar, prompt: "Check my computer and installed tools" },
  { title: "Organize Inbox", text: "Sort files without overwrites", icon: Layers3, prompt: "Organize my Inbox and check duplicates" },
  { title: "Clone repository", text: "Verify a GitHub checkout", icon: FolderGit2, prompt: "Clone " },
  { title: "Fill practice form", text: "Verify browser input", icon: ScanLine, prompt: "Fill the practice form" },
] as const;

type Recognition = { processLocally: boolean; lang: string; start: () => void; onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null; onerror: (() => void) | null; onend: (() => void) | null };
const finished = (state?: string) => ["completed", "failed", "stopped"].includes(state || "");
const LIVE = ["running", "paused"];
const eventKinds = { verified: ["Verified", "good"], completed: ["Complete", "good"], failed: ["Failed", "bad"], stopped: ["Stopped", "bad"], step: ["Action", "purple"], authorized: ["Approved", "purple"], planned: ["Plan", "purple"], paused: ["Paused", "amber"], resumed: ["Resume", "green"] };

function Status({ state }: { state: string }) {
  return <span className={"status " + state}><i />{state === "review" ? "Awaiting approval" : human(state)}</span>;
}

function Logo() {
  return <><img src="/mark.svg" alt="" width={36} height={36} /><span>AutoPilot <em>AI</em><small>DESKTOP COMPANION</small></span></>;
}

export default function Home() {
  const [view, setView] = useState<View>("control");
  const [overview, setOverview] = useState<Overview | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [task, setTask] = useState<Task | null>(null);
  const [prompt, setPrompt] = useState("");
  const [attached, setAttached] = useState<Attachment | null>(null);
  const [mode, setMode] = useState("assisted");
  const [route, setRoute] = useState("auto");
  const [provider, setProvider] = useState("planner");
  const [cloud, setCloud] = useState(false);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const [staticMode, setStaticMode] = useState(false);
  const [menu, setMenu] = useState(false);
  const [query, setQuery] = useState("");
  const [historyFilter, setHistoryFilter] = useState("");
  const [localVoice, setLocalVoice] = useState(false);
  const [listening, setListening] = useState(false);
  const command = useRef<HTMLDialogElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const lastId = useRef<number>(0);
  const reduced = useReducedMotion();
  const active = LIVE.includes(task?.state || "");

  const refresh = useCallback(async () => setOverview(await api<Overview>("/api/overview")), []);
  const refreshProviders = useCallback(async () => setProviders(await api<Provider[]>("/api/providers")), []);

  useEffect(() => {
    const recognize = (window as unknown as { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition });
    const constructor = recognize.SpeechRecognition || recognize.webkitSpeechRecognition;
    setLocalVoice(Boolean(constructor && "processLocally" in constructor.prototype));
    setStaticMode(localStorage.getItem("autopilot-static") === "true");
    let live = true;
    async function initialize() {
      try {
        const ticket = new URLSearchParams(location.hash.slice(1)).get("ticket");
        if (ticket) {
          history.replaceState(history.state, "", location.pathname);
          await api("/api/session", "POST", { ticket });
        }
        const info = await api<Overview>("/api/overview");
        if (!live) return;
        setOverview(info);
        setReady(true);
        const id = info.active || info.tasks[0]?.id;
        if (id) {
          const item = await api<Task>("/api/tasks/" + id);
          if (live) setTask(item);
        }
      } catch (e) { if (live) setError(failure(e)); }
    }
    void initialize();
    return () => { live = false; };
  }, []);

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (command.current?.open) command.current.close();
        else { setQuery(""); command.current?.showModal(); }
      }
    }
    addEventListener("keydown", shortcut);
    return () => removeEventListener("keydown", shortcut);
  }, []);

  useEffect(() => {
    if (!ready) return;
    let live = true;
    async function sample() {
      if (document.hidden) return;
      try {
        const result = await api<Metrics>("/api/metrics");
        if (live) setMetrics(result);
      } catch { if (live) setMetrics(null); }
    }
    void sample();
    void refreshProviders().catch((e) => setError(failure(e)));
    const timer = setInterval(sample, 5000);
    return () => { live = false; clearInterval(timer); };
  }, [ready, refreshProviders]);

  const taskId = task?.id;
  const taskState = task?.state;
  useEffect(() => {
    if (!taskId || finished(taskState)) return;
    let disposed = false;
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout>;
    lastId.current = 0;
    function apply(item: Task, events: EventRow[]) {
      if (disposed) return;
      if (events.length) lastId.current = Math.max(lastId.current, events[events.length - 1].id);
      setTask((old) => {
        if (old?.id !== item.id) return old;
        const merged = new Map((old.events || []).map((event) => [event.id, event]));
        events.forEach((event) => merged.set(event.id, event));
        return { ...item, events: Array.from(merged.values()).sort((a, b) => a.id - b.id) };
      });
      if (finished(item.state)) void refresh().catch(() => {});
    }
    function connect() {
      if (disposed) return;
      socket = new WebSocket("ws://" + location.host + "/stream/" + taskId + "?after=" + lastId.current);
      socket.onmessage = (message) => {
        const next = JSON.parse(message.data) as { task: Task; events: EventRow[] };
        apply(next.task, next.events);
      };
      socket.onclose = () => {
        if (disposed) return;
        timer = setTimeout(async () => {
          try {
            const item = await api<Task>("/api/tasks/" + taskId);
            apply(item, item.events || []);
            if (!finished(item.state)) connect();
          } catch { if (!disposed) timer = setTimeout(connect, 2500); }
        }, 1200);
      };
    }
    connect();
    return () => { disposed = true; clearTimeout(timer); socket?.close(); };
  }, [taskId, taskState, refresh]);

  function navigate(next: View) { setView(next); setMenu(false); setError(""); }
  function prefill(value: string) {
    navigate("control");
    setPrompt(value);
    setTimeout(() => { composer.current?.focus(); composer.current?.setSelectionRange(value.length, value.length); }, 30);
  }
  async function create(event: FormEvent) {
    event.preventDefault();
    if (!prompt.trim() && !attached) return;
    setBusy(true); setError(""); setAnnouncement("");
    try {
      setTask(await api<Task>("/api/tasks", "POST", { prompt: prompt.trim() || "Review the selected file", mode, route, provider, use_cloud: cloud, attachment: attached?.id || null }));
      setAnnouncement("Plan ready for review.");
      void refresh().catch(() => {});
    } catch (e) { setError(failure(e)); }
    finally { setBusy(false); }
  }
  async function loadTask(item: Task) {
    try { setTask(await api<Task>("/api/tasks/" + item.id)); navigate("control"); }
    catch (e) { setError(failure(e)); }
  }
  async function taskAction(action: string) {
    if (!task) return;
    setBusy(true); setError(""); setAnnouncement("");
    try {
      const path = "/api/tasks/" + task.id;
      if (action === "approve") setTask(await api<Task>(path + "/approve", "POST", { digest: task.digest }));
      else if (action === "undo") setTask(await api<Task>(path + "/undo", "POST", {}));
      else setTask(await api<Task>(path + "/control", "POST", { action }));
      void refresh().catch(() => {});
    } catch (e) { setError(failure(e)); }
    finally { setBusy(false); }
  }

  async function selectFile(file?: File) {
    if (!file) return;
    if (file.size > 5 * 1024 ** 2) { setError("The attachment limit is 5 MiB."); return; }
    setError(""); setBusy(true);
    try {
      setAttached(await api<Attachment>("/api/attachment", "POST", undefined, { headers: { "x-filename": file.name.replace(/[^ -~]/g, "_") }, body: file }));
    } catch (e) { setError(failure(e)); }
    finally { setBusy(false); if (picker.current) picker.current.value = ""; }
  }

  function listen() {
    const speech = window as unknown as { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };
    const Speech = speech.SpeechRecognition || speech.webkitSpeechRecognition;
    if (!Speech || !localVoice) return;
    const mic = new Speech();
    mic.processLocally = true;
    mic.lang = navigator.language;
    mic.onresult = (e) => { const value = e.results[0]?.[0]?.transcript; if (value) setPrompt((old) => (old + " " + value).trim()); };
    mic.onerror = () => { setListening(false); setError("Local dictation could not start. Check microphone permissions and the installed speech language."); };
    mic.onend = () => setListening(false);
    try { mic.start(); setListening(true); } catch { mic.onerror?.(); }
  }

  const selectedSection = sections.find((section) => section.id === view) || sections[0];
  const inFlight = overview?.active && overview.active !== task?.id;
  return <div className="shell">
    <aside className={"sidebar " + (menu ? "mobile-open" : "")}>
      <button className="brand" onClick={() => navigate("control")} aria-label="AutoPilot AI home"><Logo /></button>
      <button className="command-button" onClick={() => { setQuery(""); command.current?.showModal(); }}><Search size={17} /><span>Find a command</span><kbd>Ctrl K</kbd></button>
      <div className="nav-label">WORKSPACE</div>
      <nav aria-label="Workspace">{sections.map(({ id, name, icon: Icon }) => <button key={id} className={view === id ? "selected" : ""} aria-current={view === id ? "page" : undefined} onClick={() => navigate(id)}><Icon size={18} strokeWidth={1.7} /><span>{name}</span>{view === id && <span className="nav-signal" />}</button>)}</nav>
      <div className="sidebar-end">
        <a className="intro-link" href="/welcome/"><ArrowUpRight size={16} /> About AutoPilot</a>
        <div className="local-panel"><div className="local-icon"><Fingerprint size={19} /></div><div><b>Local companion</b><small><i className={"small-led " + (ready ? "green" : "")} />{ready ? "Connected" : "Waiting for launcher"}</small></div></div>
      </div>
    </aside>
    <div className="main">
      <header className="topbar">
        <div className="breadcrumbs"><button className="icon-button mobile-toggle" aria-label="Toggle navigation" onClick={() => setMenu(!menu)}>{menu ? <X size={20} /> : <Menu size={20} />}</button><span>Workspace</span><ChevronRight size={14} /><b>{selectedSection.name}</b></div>
        <div className="top-right"><span className="privacy-pill"><ShieldCheck size={15} /> {cloud ? "Cloud planning enabled" : "Local by default"}</span><span className="owner" title="Local owner">A</span></div>
      </header>
      <main className="content">
        <div className="heading"><div className="eyebrow"><span /> AUTOPILOT WORKSPACE</div><h1>{selectedSection.name}<sup>.</sup></h1><p>{selectedSection.description}</p></div>
        {error && <div className="error banner" role="alert"><span>{error}</span><button className="icon-button" aria-label="Dismiss error" onClick={() => setError("")}><X size={17} /></button></div>}
        <p className="sr-only" aria-live="polite">{announcement}</p>
        <AnimatePresence mode="wait" initial={false}><motion.div key={view} initial={reduced ? false : { opacity: 0, y: 7 }} animate={{ opacity: 1, y: 0 }} exit={reduced ? undefined : { opacity: 0, y: -4 }} transition={{ duration: 0.16 }}>
          {view === "control" && <>
            <section className="panel hero" aria-label="Command composer">
              <div className="hero-main">
                <div className="hero-title"><div className="hero-icon"><Sparkles size={20} /></div><div><h2>Mission control</h2><p>What should AutoPilot do?</p></div></div>
                <form onSubmit={create}>
                  <div className="composer">
                    <textarea ref={composer} aria-label="Task request" placeholder="Try “Check my computer and run the subnet exercise”" value={prompt} maxLength={1800} onChange={(event) => setPrompt(event.target.value)} />
                    <div className="compose-actions">
                      <div className="compose-tools">
                        <input type="file" hidden ref={picker} accept=".txt,.md,.pdf,.docx,.csv,.json,.log" onChange={(event) => void selectFile(event.target.files?.[0])} />
                        <button type="button" className="icon-button" title="Attach a text document" aria-label="Attach a document" onClick={() => picker.current?.click()} disabled={!ready || busy}><Paperclip size={18} /></button>
                        {localVoice && <button type="button" className="icon-button" aria-label="Local dictation" title="Local dictation" disabled={listening} onClick={listen}><AudioLines size={18} /></button>}
                        {attached && <button type="button" className="attach-tag" title={"Remove " + attached.name} onClick={() => setAttached(null)}>{attached.name}<X size={13} /></button>}
                      </div>
                      <button className="primary build" disabled={!ready || busy || (!prompt.trim() && !attached)}>{busy ? "Working…" : "Build plan"} <ArrowRight size={17} /></button>
                    </div>
                  </div>
                  <div className="settings">
                    <label className="select-cell"><ShieldCheck size={15} /><select aria-label="Permission mode" value={mode} onChange={(e) => setMode(e.target.value)}><option value="assisted">Assisted</option><option value="observe">Observe</option></select><ChevronDown size={12} /></label>
                    <label className="select-cell"><Zap size={15} /><select aria-label="Routing profile" value={route} onChange={(e) => { setRoute(e.target.value); if (e.target.value === "private") { setCloud(false); setProvider((old) => providers.some((p) => p.id === old && !p.local) ? "auto" : old); } }}><option value="auto">Auto</option><option value="turbo">Turbo</option><option value="balanced">Balanced</option><option value="deep">Deep reasoning</option><option value="economy">Economy</option><option value="private">Private</option></select><ChevronDown size={12} /></label>
                    <label className="select-cell model-select"><Cpu size={15} /><select aria-label="Model provider" value={provider} onChange={(e) => setProvider(e.target.value)}><option value="planner">Built-in planner</option><option value="auto">Auto-select model</option>{providers.filter((p) => p.enabled && p.model && (p.local || (cloud && route !== "private"))).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select><ChevronDown size={12} /></label>
                    <label className="cloud-option"><input type="checkbox" checked={cloud} disabled={route === "private"} onChange={(e) => { setCloud(e.target.checked); if (!e.target.checked && providers.some((p) => p.id === provider && !p.local)) setProvider("planner"); }} /> Cloud</label>
                  </div>
                </form>
              </div>
              <div className="hero-visual"><Core active={active} staticMode={staticMode} /><div className="core-caption"><span><i className={"small-led " + (ready ? "green" : "")} /> {active ? "EXECUTING" : ready ? "CORE READY" : "CORE OFFLINE"}</span><span>LOCAL ENGINE</span></div></div>
            </section>
            <div className="subhead"><h2>Quick actions</h2></div>
            <div className="quick-grid">{quick.map(({ title, text, icon: Icon, prompt: seed }) => <button key={title} className="panel quick-tile" onClick={() => prefill(seed)}><div className="tile-icon"><Icon size={18} strokeWidth={1.7} /></div><span><b>{title}</b><small>{text}</small></span><ArrowUpRight size={15} className="tile-arrow" /></button>)}</div>
            <div className="operations-grid">
              <section className="panel activity-panel" aria-label="Activity">
                <div className="panel-header"><div><Activity size={19} /><h2>Activity</h2></div>{task && <Status state={task.state} />}</div>
                {inFlight && <button className="jump" onClick={() => { const found = overview?.tasks.find((item) => item.id === overview.active); if (found) void loadTask(found); }}>View the active run <ArrowRight size={15} /></button>}
                {task ? <ActivityPanel task={task} tools={overview?.tools || []} busy={busy} onAction={taskAction} onSaved={() => setAnnouncement("Workflow saved.")} /> : <div className="empty"><div><ListChecks size={24} /></div><h3>Waiting for a task</h3><p>Build a plan to review and see real tool activity here.</p></div>}
              </section>
              <System metrics={metrics} path={overview?.workspace} />
            </div>
          </>}
          {view === "workflows" && <Workflows tools={overview?.tools || []} onRun={(item) => { setTask(item); navigate("control"); void refresh().catch(() => {}); }} />}
          {view === "providers" && <Providers providers={providers} refresh={refreshProviders} />}
          {view === "notes" && <Notes />}
          {view === "permissions" && <Permissions overview={overview} staticMode={staticMode} setStatic={(value) => { setStaticMode(value); localStorage.setItem("autopilot-static", String(value)); }} />}
          {view === "history" && <section className="panel section-panel"><div className="history-head"><h2><History size={17} /> Previous runs</h2><label className="search-field"><Search size={15} /><input value={historyFilter} onChange={(e) => setHistoryFilter(e.target.value)} placeholder="Filter by title or status" /></label></div>
            {overview?.tasks.filter((item) => (item.title + " " + item.state).toLowerCase().includes(historyFilter.toLowerCase())).map((item) =>
              <button key={item.id} className="list-row history-row" onClick={() => loadTask(item)}><Terminal size={16} /><span><b>{item.title}</b><small>{new Date(item.created).toLocaleString()}</small></span><Status state={item.state} /><ChevronRight size={15} /></button>)}
            {!overview?.tasks.some((item) => (item.title + " " + item.state).toLowerCase().includes(historyFilter.toLowerCase())) && <p className="muted">No matching runs.</p>}
          </section>}
        </motion.div></AnimatePresence>
      </main>
    </div>
    <dialog className="palette panel" ref={command} onClick={(e) => { if (e.target === e.currentTarget) command.current?.close(); }}>
      <div className="palette-head"><Command size={19} /><input autoFocus aria-label="Search commands" placeholder="Search actions or pages…" value={query} onChange={(e) => setQuery(e.target.value)} /><button className="icon-button" aria-label="Close command palette" onClick={() => command.current?.close()}><X size={18} /></button></div>
      <div className="palette-results">
      {[...sections.map((section) => ({ title: section.name, action: () => navigate(section.id), icon: section.icon })), ...quick.map((item) => ({ title: item.title, action: () => prefill(item.prompt), icon: item.icon }))]
        .filter((item) => item.title.toLowerCase().includes(query.toLowerCase())).map(({ title, action, icon: Icon }) => <button className="list-row" key={title} onClick={() => { command.current?.close(); action(); }}><Icon size={17} /><span>{title}</span><ChevronRight size={16} /></button>)}
      </div>
    </dialog>
  </div>;
}

function ActivityPanel({ task, tools, busy, onAction, onSaved }: { task: Task; tools: Overview["tools"]; busy: boolean; onAction: (action: string) => void; onSaved: () => void }) {
  const [workflowName, setWorkflowName] = useState("");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { setWorkflowName(task.title); setSaved(false); setError(""); }, [task.id, task.title]);
  const events = task.events || [];
  const lastImage = [...events].reverse().find((event) => typeof event.details.screenshot === "string");
  const duration = task.started && task.ended ? Math.max(0, (Date.parse(task.ended) - Date.parse(task.started)) / 1000) : null;
  async function save(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    try { await api("/api/workflows", "POST", { task_id: task.id, name: workflowName }); setSaved(true); onSaved(); }
    catch (e) { setError(failure(e)); } finally { setSaving(false); }
  }
  return <div className="activity-body">
    <div className="run-heading"><div><h3>{task.title}</h3><p>{task.usage?.provider === "local" ? "Local model" : task.source === "local" ? "Built-in planner" : human(task.source)}{duration !== null && " · " + duration.toFixed(2) + " s"}</p></div>{LIVE.includes(task.state) && <div className="button-row">
      <button className="icon-button" title={task.state === "paused" ? "Resume" : "Pause"} aria-label={task.state === "paused" ? "Resume" : "Pause"} disabled={busy} onClick={() => onAction(task.state === "paused" ? "resume" : "pause")}>{task.state === "paused" ? <Play size={15} /> : <Pause size={15} />}</button>
      <button className="icon-button danger" title="Stop run" aria-label="Stop run" disabled={busy} onClick={() => onAction("stop")}><Square size={15} /></button></div>}</div>
    {task.usage && <div className="usage-row"><span>{task.usage.model}</span><span>{task.usage.latency} ms</span><span>{task.usage.input_tokens ?? "—"} in / {task.usage.output_tokens ?? "—"} out</span><span>{task.usage.cost_usd === null ? "Cost unavailable" : "$" + task.usage.cost_usd.toFixed(6)}</span></div>}
    {task.state === "review" && <div className="review">
      {task.plan.steps.map((step, index) => { const tool = tools.find((item) => item.id === step.tool); return <div className="review-step" key={index}><span className="step-index">{String(index + 1).padStart(2, "0")}</span><div><b>{tool?.name || human(step.tool)}</b><p>{tool?.scope}</p>
        {Object.entries(step).filter(([key, value]) => key !== "tool" && value !== null).map(([key, value]) => <code key={key}>{human(key)} · {value}</code>)}</div></div>; })}
      <div className="button-row"><button className="primary" disabled={busy} onClick={() => onAction("approve")}><Play size={15} /> Approve and run</button><button className="secondary" disabled={busy} onClick={() => onAction("stop")}>Discard plan</button></div>
    </div>}
    {task.error && <p className="error" role="alert">{task.error}</p>}
    {events.length > 0 && <ol className="timeline">{events.map((event) => {
      const [label, tone] = eventKinds[event.type as keyof typeof eventKinds] || [human(event.type), "neutral"];
      const print = Object.keys(event.details).length > 0;
      return <li key={event.id}><span className={"event-marker " + tone}>{tone === "good" ? <Check size={13} /> : tone === "bad" ? <X size={13} /> : <i />}</span><div className="event-copy"><div className="event-meta"><span>{label}</span><time dateTime={event.created}>{timestamp(event.created)}</time></div><p>{event.message}</p>
        {print && <details className="event-details"><summary>View evidence</summary><pre>{JSON.stringify(event.details, null, 2)}</pre></details>}</div></li>;
    })}</ol>}
    {lastImage && <details className="details"><summary>Browser screenshot</summary><img className="evidence-image" alt="The completed fields in the isolated practice form" src={"/artifacts/" + String(lastImage.details.screenshot)} loading="lazy" /></details>}
    {finished(task.state) && events.some((event) => event.type === "moved") && <button className="secondary" disabled={busy} onClick={() => onAction("undo")}><Undo2 size={16} /> Undo file moves</button>}
    {task.state === "completed" && <form className="workflow-save" onSubmit={save}>
      {saved ? <p className="success"><CircleCheck size={16} /> Saved to Workflows</p> : <><input aria-label="Workflow name" value={workflowName} maxLength={80} onChange={(e) => setWorkflowName(e.target.value)} /><button className="secondary" disabled={saving || !workflowName.trim()}><Layers3 size={16} /> Save workflow</button></>}
      {error && <p className="error" role="alert">{error}</p>}
    </form>}
  </div>;
}

function System({ metrics, path }: { metrics: Metrics | null; path?: string }) {
  const items = [{ label: "CPU", icon: Cpu, value: metrics?.cpu }, { label: "Memory", icon: MemoryStick, value: metrics?.memory }, { label: "Disk", icon: HardDrive, value: metrics?.disk }];
  return <section className="panel system-panel" aria-label="Local resources"><div className="panel-header"><div><Cpu size={19} /><h2>Local resources</h2></div><span className="live"><i className={"small-led " + (metrics ? "green" : "")} />{metrics ? "LIVE" : "OFFLINE"}</span></div>
    <div className="system-body">{items.map(({ label, icon: Icon, value }) => <div className="meter" key={label}><div><Icon size={15} /><span>{label}</span><b>{value === undefined ? "—" : value.toFixed(0) + "%"}</b></div><div className="meter-track" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={value}><span style={{ width: (value ?? 0) + "%" }} /></div></div>)}
      {metrics && <p className="hardware">{metrics.os} · {metrics.cores} logical cores · {metrics.memory_gb} GB RAM</p>}
    </div>
    {path && <details className="workspace"><summary>Workspace path <ArrowDown size={13} /></summary><code>{path}</code></details>}
  </section>;
}
