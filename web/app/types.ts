export type Step = { tool: string; [key: string]: string | number | null };
export type EventRow = { id: number; type: string; message: string; details: Record<string, unknown>; created: string };
export type Usage = { provider: string; model: string; latency: number; input_tokens: number | null; output_tokens: number | null; cost_usd: number | null };
export type Task = { id: string; title: string; prompt: string; state: string; source: string; mode: string; digest: string; created: string; started?: string; ended?: string; error?: string; plan: { title: string; steps: Step[] }; events?: EventRow[]; usage?: Usage };
export type Tool = { id: string; name: string; scope: string; read_only: boolean };
export type Overview = { tasks: Task[]; workspace: string; active: string | null; tools: Tool[] };
export type Metrics = { cpu: number; memory: number; disk: number; memory_gb: number; cores: number; os: string; python: string };
export type Attachment = { id: string; name: string; size: number };
export type Workflow = { id: string; name: string; trusted: boolean; created: string; plan: { title: string; steps: Step[] } };
export type Note = { id: string; title: string; text: string; created: string };
export type Provider = { id: string; name: string; kind: string; local: boolean; endpoint: string; has_key: boolean; enabled: boolean; model: string; preference: string; region: string; input_price: number | null; output_price: number | null; check: { latency: number; models: string[] } | null };

export function human(value: string) {
  return value.replaceAll("_", " ").replace(/^\w/, (letter) => letter.toUpperCase());
}

export async function api<T>(path: string, method = "GET", data?: object, options?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    ...(data ? { headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) } : {}),
    ...options,
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "The companion could not complete the request.");
  return payload as T;
}

export function failure(error: unknown) {
  return error instanceof Error ? error.message : "The companion could not complete the request.";
}

export function timestamp(value: string) {
  return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
