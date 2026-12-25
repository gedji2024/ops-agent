export type Mode = "demo" | "model";
export type Status = "awaiting_approval" | "needs_human_review" | "closed";

export interface ToolSpan {
  type: "tool";
  name: string;
  args: Record<string, unknown>;
  result: string;
  latency_s: number;
}
export type Span = ToolSpan | { type: "llm"; latency_s: number } | { type: "scripted" };

export interface Launch {
  fault: string;
  seed: number;
  injected: boolean;
  mode: Mode;
  false_evidence: boolean;
}

export interface Run {
  incident: string;
  status: Status;
  mode: Mode;
  host: string;
  alarm: string;
  fault: string | null;
  action: string | null;
  runbook: string | null;
  evidence: string | null;
  action_id: string | null;
  problems: string[];
  usage: { llm_calls: number; prompt_tokens: number; completion_tokens: number; latency_s: number };
  trace: Span[];
}

export interface Action {
  id: string;
  action: string;
  target: string;
  incident: string;
  digest: string;
  status: string;
  expires: number;
}

export interface Decision {
  action: string;
  target: string;
  result: "simulated" | "rejected";
}

async function call<T>(path: string, key: string, body?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: { "x-api-key": key, ...(body ? { "content-type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("The server cannot be reached.");
  }
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    if (r.status === 401) throw new Error("This key was refused.");
    throw new Error(typeof data?.detail === "string" ? data.detail : `Request failed (${r.status}).`);
  }
  return data as T;
}

export const getFaults = () => call<string[]>("/demo/faults", "");
export const launch = (key: string, body: Launch) => call<Run>("/demo/incidents", key, body);
export const getAction = (key: string, id: string) => call<Action>(`/actions/${id}`, key);
export const decide = (key: string, a: Action, approver: string, choice: "approve" | "reject") =>
  call<Decision>(`/actions/${a.id}/${choice}`, key, { digest: a.digest, approver });
