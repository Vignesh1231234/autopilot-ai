"use client";

import { FormEvent, useEffect, useState } from "react";
import { ArrowDown, ArrowRight, ArrowUp, Check, ChevronRight, Cpu, FolderOpen, KeyRound, Layers, Search, ShieldCheck, Trash2, X } from "lucide-react";
import { Background, Handle, Position, ReactFlow, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api, failure, human, type Note, type Overview, type Provider, type Task, type Tool, type Workflow } from "./types";

function WorkflowNode({ data }: NodeProps) {
  return <div className="workflow-node"><Handle type="target" position={Position.Left} /><span>0{String(data.number)}</span>{String(data.label)}<Handle type="source" position={Position.Right} /></div>;
}

const nodeTypes = { action: WorkflowNode };

export function Workflows({ tools, onRun }: { tools: Tool[]; onRun: (task: Task) => void }) {
  const [items, setItems] = useState<Workflow[]>([]);
  const [selected, setSelected] = useState<Workflow | null>(null);
  const [order, setOrder] = useState<number[]>([]);
  const [name, setName] = useState("");
  const [trusted, setTrusted] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<Workflow[]>("/api/workflows").then(setItems).catch((e) => setError(failure(e))); }, []);
  function choose(item: Workflow) {
    setSelected(item);
    setOrder(item.plan.steps.map((_, index) => index));
    setName(item.name);
    setTrusted(item.trusted);
    setError("");
  }
  function shift(index: number, amount: number) {
    const next = order.slice();
    [next[index], next[index + amount]] = [next[index + amount], next[index]];
    setOrder(next);
    setTrusted(false);
  }
  async function action(operation: "save" | "run" | "delete") {
    if (!selected) return;
    const path = "/api/workflows/" + selected.id;
    setError("");
    setBusy(true);
    try {
      if (operation === "run") {
        const dirty = name !== selected.name || trusted !== selected.trusted || order.some((n, i) => n !== i);
        const task = await api<Task>(path + "/run", "POST", { trusted: !dirty && selected.trusted });
        onRun(task);
      } else if (operation === "save") {
        const result = await api<Workflow>(path, "PUT", { order, name, trusted });
        setItems((previous) => previous.map((item) => item.id === result.id ? result : item));
        choose(result);
      } else {
        await api(path, "DELETE");
        setItems((previous) => previous.filter((item) => item.id !== selected.id));
        setSelected(null);
      }
    } catch (e) { setError(failure(e)); }
    finally { setBusy(false); }
  }
  return <div className="section-grid">
    <div className="panel section-panel"><h2><Layers size={17} /> Recorded workflows</h2>
      {items.length === 0 && <p className="muted">Save a completed run from Activity to build your library.</p>}
      {items.map((item) => <button className={"list-row " + (selected?.id === item.id ? "picked" : "")} key={item.id} onClick={() => choose(item)}>
        <Layers size={16} /><span><b>{item.name}</b><small>{item.plan.steps.length} steps{item.trusted && " · Trusted read-only"}</small></span><ChevronRight size={15} /></button>)}
    </div>
    <div className="panel section-panel"><h2>Workflow editor</h2>
      {selected ? <>
        <label className="label">Workflow name<input maxLength={80} value={name} onChange={(e) => setName(e.target.value)} /></label>
        <div className="workflow-graph dark">
          <ReactFlow key={selected.id + order.join("-")} fitView nodesConnectable={false} nodeTypes={nodeTypes}
            nodes={order.map((original, index) => ({ id: String(index), type: "action", position: { x: index * 233, y: 0 },
              data: { number: index + 1, label: human(selected.plan.steps[original].tool) } }))}
            edges={order.slice(1).map((_, index) => ({ id: "link-" + index, source: String(index), target: String(index + 1), animated: true, style: { stroke: "#a391ff", strokeWidth: 2 } }))}
            proOptions={{ hideAttribution: true }}><Background color="#545171" /></ReactFlow>
        </div>
        {order.map((original, index) => <div className="step-line" key={original}><span>{index + 1}.</span><b>{human(selected.plan.steps[original].tool)}</b>
          <button className="icon-button" aria-label="Move step up" onClick={() => shift(index, -1)} disabled={!index}><ArrowUp size={15} /></button>
          <button className="icon-button" aria-label="Move step down" onClick={() => shift(index, 1)} disabled={index === order.length - 1}><ArrowDown size={15} /></button></div>)}
        <label className="check-label"><input type="checkbox" checked={trusted} disabled={selected.plan.steps.some((step) => !tools.find((tool) => tool.id === step.tool)?.read_only)} onChange={(e) => setTrusted(e.target.checked)} /> Allow this read-only workflow to run without review</label>
        <div className="button-row"><button className="primary" onClick={() => action("run")} disabled={busy || name !== selected.name || trusted !== selected.trusted || order.some((n, i) => n !== i)}>Run workflow <ArrowRight size={16} /></button>
          <button className="secondary" onClick={() => action("save")} disabled={busy || !name.trim()}>Save changes</button><button className="icon-button danger" aria-label="Delete workflow" onClick={() => action("delete")} disabled={busy}><Trash2 size={16} /></button></div>
      </> : <p className="muted">Select a workflow to see its steps and run it again.</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  </div>;
}

export function Providers({ providers, refresh }: { providers: Provider[]; refresh: () => Promise<void> }) {
  const [selected, setSelected] = useState("");
  const current = providers.find((item) => item.id === selected) || providers[0];
  if (!current) return <section className="panel section-panel"><p className="muted">Loading model providers…</p></section>;
  return <div className="section-grid">
    <section className="panel section-panel"><h2><Cpu size={17} /> Model providers</h2>
      {providers.map((item) => <button className={"list-row " + (current.id === item.id ? "picked" : "")} key={item.id} onClick={() => setSelected(item.id)}>
        <span className={"small-led " + (item.check && item.enabled ? "green" : "")} /><span><b>{item.name}</b><small>{!item.enabled ? "Disabled" : item.check ? "Connection checked" : item.model ? "Model saved" : item.local ? "Local endpoint" : "Setup available"}</small></span><ChevronRight size={15} /></button>)}
    </section>
    <ProviderEditor key={current.id} provider={current} refresh={refresh} />
  </div>;
}

function ProviderEditor({ provider: p, refresh }: { provider: Provider; refresh: () => Promise<void> }) {
  const [model, setModel] = useState(p.model);
  const [endpoint, setEndpoint] = useState(p.local ? p.endpoint : "");
  const [key, setKey] = useState("");
  const [region, setRegion] = useState(p.region);
  const [preference, setPreference] = useState(p.preference);
  const [enabled, setEnabled] = useState(p.enabled);
  const [input, setInput] = useState(p.input_price?.toString() || "");
  const [output, setOutput] = useState(p.output_price?.toString() || "");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function call(operation: "save" | "test" | "clear") {
    setMessage("");
    setError("");
    setBusy(true);
    try {
      if (operation !== "test") {
        await api("/api/providers/" + p.id, "PUT", { model, endpoint, region, preference, enabled,
          input_price: input ? Number(input) : null, output_price: output ? Number(output) : null,
          api_key: key || null, clear_key: operation === "clear" });
        setKey("");
        setMessage(operation === "clear" ? "Stored key cleared." : "Provider settings saved.");
      } else {
        const result = await api<{ latency: number; models: string[] }>("/api/providers/" + p.id + "/check", "POST", {});
        setMessage("Connected in " + result.latency + " ms · " + result.models.length + " model IDs returned");
      }
      await refresh();
    } catch (err) { setError(failure(err)); if (operation === "test") await refresh().catch(() => {}); }
    finally { setBusy(false); }
  }
  return <section className="panel section-panel provider-editor">
    <h2><KeyRound size={17} /> {p.name}</h2><p className="muted">{p.local ? "Plans stay on this device when you use a loopback model." : p.kind === "aws" ? "Uses the companion’s existing AWS credential profile and region. Cloud planning is opt-in." : "Provider credentials are encrypted with Windows DPAPI. Only opted-in prompts go to this provider."}</p>
    <form onSubmit={(e) => { e.preventDefault(); void call("save"); }}>
      {p.local && <label className="label">Endpoint<input value={endpoint} onChange={(e) => setEndpoint(e.target.value)} /></label>}
      {!p.local && p.kind !== "aws" && <label className="label">API key<input type="password" autoComplete="off" placeholder={p.has_key ? "Key saved · enter to replace" : "Enter provider key"} value={key} onChange={(e) => setKey(e.target.value)} /></label>}
      {p.kind === "aws" && <label className="label">AWS region<input value={region} onChange={(e) => setRegion(e.target.value)} /></label>}
      <div className="form-columns">
        <label className="label">Model ID<input list="discovered-models" placeholder="Choose or enter a model" value={model} onChange={(e) => setModel(e.target.value)} /><datalist id="discovered-models">{p.check?.models.map((id) => <option key={id} value={id} />)}</datalist></label>
        <label className="label">Routing preference<select value={preference} onChange={(e) => setPreference(e.target.value)}><option value="general">General</option><option value="fast">Fast</option><option value="deep">Reasoning</option><option value="economy">Economy</option></select></label>
        <label className="label">Input USD per million tokens<input type="number" min="0" max="5000" step="any" value={input} onChange={(e) => setInput(e.target.value)} /></label>
        <label className="label">Output USD per million tokens<input type="number" min="0" max="5000" step="any" value={output} onChange={(e) => setOutput(e.target.value)} /></label>
      </div>
      <label className="check-label"><input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} /> Allow this provider for planning</label>
      <div className="button-row"><button className="primary" disabled={busy}>Save settings</button><button type="button" className="secondary" disabled={busy} onClick={() => call("test")}>Test connection</button>
        {p.has_key && <button type="button" className="icon-button danger" aria-label="Clear stored key" disabled={busy} onClick={() => call("clear")}><Trash2 size={16} /></button>}</div>
    </form>
    {message && <p className="success" role="status"><Check size={15} /> {message}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {p.check && p.check.models.length > 0 && <details className="details"><summary>Discovered models ({p.check.models.length})</summary>
      <div className="model-list">{p.check.models.map((id) => <button key={id} className="mini" onClick={() => setModel(id)}>{id}</button>)}</div></details>}
  </section>;
}

export function Notes() {
  const [notes, setNotes] = useState<Note[]>([]);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api<Note[]>("/api/notes?q=" + encodeURIComponent(query)).then((items) => { if (live) setNotes(items); }).catch((e) => { if (live) setError(failure(e)); });
    return () => { live = false; };
  }, [query]);
  const reload = async () => setNotes(await api<Note[]>("/api/notes?q=" + encodeURIComponent(query)));

  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      await api(editing ? "/api/notes/" + editing : "/api/notes", editing ? "PUT" : "POST", { title, text: body });
      setTitle(""); setBody(""); setEditing(null); setError("");
      await reload();
    } catch (e) { setError(failure(e)); }
  }

  return <div className="section-grid">
    <section className="panel section-panel"><h2>Local notes</h2><label className="search-field"><Search size={16} /><input placeholder="Search notes" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
      {!notes.length && <p className="muted">No matching notes.</p>}
      {notes.map((note) => <article className="note-item" key={note.id}><div><button className="text-button" onClick={() => { setTitle(note.title); setBody(note.text); setEditing(note.id); }}>{note.title}</button><button className="icon-button danger" aria-label={"Delete " + note.title} onClick={async () => { try { await api("/api/notes/" + note.id, "DELETE"); if (editing === note.id) { setEditing(null); setTitle(""); setBody(""); } await reload(); } catch (e) { setError(failure(e)); } }}><Trash2 size={15} /></button></div><p>{note.text}</p></article>)}
    </section>
    <section className="panel section-panel"><h2>{editing ? "Edit note" : "New note"}</h2><form onSubmit={save}><label className="label">Title<input required maxLength={80} value={title} onChange={(e) => setTitle(e.target.value)} /></label><label className="label">Note<textarea required maxLength={1800} value={body} onChange={(e) => setBody(e.target.value)} /></label><div className="button-row"><button className="primary">Save note</button>{editing && <button type="button" className="secondary" onClick={() => { setEditing(null); setTitle(""); setBody(""); }}><X size={14} /> Cancel</button>}</div></form>{error && <p className="error" role="alert">{error}</p>}</section>
  </div>;
}

export function Permissions({ overview, staticMode, setStatic }: { overview: Overview | null; staticMode: boolean; setStatic: (value: boolean) => void }) {
  return <div className="section-grid permissions-grid"><section className="panel section-panel"><h2><ShieldCheck size={18} /> Execution policy</h2><div className="policy"><h3>Observe</h3><p>Run read-only inspections after previewing the plan.</p></div><div className="policy"><h3>Assisted</h3><p>Approve each plan before any tool runs. The approval is bound to the reviewed steps and arguments.</p></div><div className="policy"><h3>Trusted workflows</h3><p>Authorize a saved read-only workflow for replay. Write actions always open review.</p></div><div className="policy"><h3>Graphics</h3><label className="check-label"><input type="checkbox" checked={staticMode} onChange={(e) => setStatic(e.target.checked)} /> Use static graphics</label></div><div className="policy"><h3><FolderOpen size={16} /> Managed workspace</h3><p className="workspace-path">{overview?.workspace}</p></div></section>
    <section className="panel section-panel"><h2>Available tools</h2>{overview?.tools.map((tool) => <div className="policy" key={tool.id}><h3>{tool.name}<span className="pill">{tool.read_only ? "Read only" : "Review required"}</span></h3><p>{tool.scope}</p></div>)}</section></div>;
}
