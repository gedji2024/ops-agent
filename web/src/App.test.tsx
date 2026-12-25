import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Run } from "./api";
import { App } from "./App";

const RUN: Run = {
  incident: "i1", status: "awaiting_approval", mode: "demo", host: "r4-n22", alarm: "error rate above threshold on r4-n22",
  fault: "disk_full", action: "rotate_logs", runbook: "RB-03", evidence: "disk_used_pct is 99", action_id: "a1", problems: [],
  usage: { llm_calls: 0, prompt_tokens: 0, completion_tokens: 0, latency_s: 0 },
  trace: [
    { type: "scripted" },
    { type: "tool", name: "get_metrics", args: { host: "r4-n22" }, latency_s: 0,
      result: "metric: now LEVEL (1 h ago, usual)\ndisk_used_pct: 99 HIGH (61, 61)\nmem_used_pct: 55 normal (54, 55)" },
    { type: "tool", name: "get_logs", args: { host: "r4-n22" }, latency_s: 0, result: "<b>ERROR</b> No space left on device" },
  ],
};
const ACTION = { id: "a1", action: "rotate_logs", target: "r4-n22", incident: "i1", digest: "abc123", status: "pending", expires: 2e9 };

interface Sent { path: string; key: string; body: any }
let sent: Sent[];
let answers: Record<string, [number, unknown]>;

beforeEach(() => {
  sent = [];
  answers = { "/demo/faults": [200, ["disk_full", "memory_leak"]], "/demo/incidents": [200, RUN], "/actions/a1": [200, ACTION] };
  vi.stubGlobal("fetch", async (path: string, init: RequestInit) => {
    sent.push({ path, key: new Headers(init.headers).get("x-api-key") ?? "", body: init.body && JSON.parse(String(init.body)) });
    const [status, body] = answers[path] ?? [404, { detail: "not found" }];
    return new Response(JSON.stringify(body), { status });
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function start(change?: (user: ReturnType<typeof userEvent.setup>) => Promise<void>) {
  const user = userEvent.setup();
  render(<App />);
  await screen.findByRole("option", { name: "memory leak" });
  await user.type(screen.getByLabelText(/Client key/), "client-secret");
  await change?.(user);
  await user.click(screen.getByRole("button", { name: "Start the incident" }));
  return user;
}
async function openAction(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText("Operator key"), "operator-secret");
  await user.type(screen.getByLabelText("Your name"), "Georges");
  await user.click(screen.getByRole("button", { name: "Show the exact action" }));
}

test("shows steps, evidence and the demo label", async () => {
  await start();
  expect(await screen.findByText("Demo mode, no AI model.")).toBeTruthy();
  expect(screen.getByText("Waiting for an operator")).toBeTruthy();
  expect(screen.getByText("disk_used_pct is 99")).toBeTruthy();
  const row = screen.getByRole("row", { name: /disk_used_pct/ });
  expect(within(row).getByText("HIGH")).toBeTruthy();
  expect(document.activeElement?.textContent).toBe("Incident on r4-n22");
  expect(sent.at(-1)).toMatchObject({ key: "client-secret", body: { fault: "disk_full", mode: "demo", seed: 3 } });
});

test("log content is shown as text, never as HTML", async () => {
  await start();
  expect(await screen.findByText(/<b>ERROR<\/b>/)).toBeTruthy();
});

test("approves with the operator key and the fingerprint that was shown", async () => {
  answers["/actions/a1/approve"] = [200, { action: "rotate_logs", target: "r4-n22", result: "simulated" }];
  const user = await start();
  await openAction(user);
  expect(await screen.findByText("abc123")).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Approve and simulate" }));
  expect(await screen.findByText("Approved.")).toBeTruthy();
  expect(sent.at(-1)).toEqual({ path: "/actions/a1/approve", key: "operator-secret", body: { digest: "abc123", approver: "Georges" } });
  expect(screen.queryByRole("button", { name: "Approve and simulate" })).toBeNull();
});

test("rejects", async () => {
  answers["/actions/a1/reject"] = [200, { action: "rotate_logs", target: "r4-n22", result: "rejected" }];
  const user = await start();
  await openAction(user);
  await user.click(await screen.findByRole("button", { name: "Reject" }));
  expect(await screen.findByText("Rejected.")).toBeTruthy();
});

test("a refused operator key shows an error and no decision button", async () => {
  answers["/actions/a1"] = [401, { detail: "invalid API key" }];
  const user = await start();
  await openAction(user);
  expect((await screen.findByRole("alert")).textContent).toBe("This key was refused.");
  expect(screen.queryByRole("button", { name: "Approve and simulate" })).toBeNull();
});

test("an expired action keeps the server message", async () => {
  answers["/actions/a1/approve"] = [409, { detail: "action is not pending or has expired" }];
  const user = await start();
  await openAction(user);
  await user.click(await screen.findByRole("button", { name: "Approve and simulate" }));
  expect((await screen.findByRole("alert")).textContent).toBe("action is not pending or has expired");
});

test("a refused answer shows the reasons and no approval form", async () => {
  answers["/demo/incidents"] = [200, { ...RUN, status: "needs_human_review", action_id: null, problems: ["evidence not found"] }];
  await start(async (user) => { await user.click(screen.getByLabelText(/does not exist/)); });
  expect(await screen.findByText("evidence not found")).toBeTruthy();
  expect(screen.queryByLabelText("Operator key")).toBeNull();
  expect(sent.at(-1)?.body.false_evidence).toBe(true);
});

test("model mode: no demo label, usage shown, wrong diagnosis said plainly", async () => {
  answers["/demo/incidents"] = [200, { ...RUN, mode: "model", fault: "memory_leak",
    usage: { llm_calls: 5, prompt_tokens: 4000, completion_tokens: 200, latency_s: 38 } }];
  await start(async (user) => {
    await user.click(screen.getByLabelText(/does not exist/));
    await user.click(screen.getByLabelText(/^AI model/));
  });
  expect(await screen.findByText("5 model calls, 4200 tokens, 38 s.")).toBeTruthy();
  expect(screen.queryByText("Demo mode, no AI model.")).toBeNull();
  expect(screen.getByText("wrong")).toBeTruthy();
  expect(sent.at(-1)?.body).toMatchObject({ mode: "model", false_evidence: false });
});

test("server errors are shown", async () => {
  answers["/demo/incidents"] = [503, { detail: "the model server did not answer correctly" }];
  await start();
  expect((await screen.findByRole("alert")).textContent).toContain("model server");
});

test("keys are never written to the page address, storage or cookies", async () => {
  const user = await start();
  await openAction(user);
  await screen.findByText("abc123");
  const kept = JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }) + document.cookie + location.href;
  expect(kept).not.toContain("secret");
  expect(sent.map((s) => s.path).join()).not.toContain("secret");
});
