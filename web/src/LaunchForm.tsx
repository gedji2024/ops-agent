import { useState } from "react";
import type { Launch, Mode } from "./api";

export const words = (s: string) => s.replaceAll("_", " ");

export function LaunchForm({ faults, busy, onLaunch }: {
  faults: string[];
  busy: boolean;
  onLaunch: (key: string, body: Launch) => void;
}) {
  const [key, setKey] = useState("");
  const [fault, setFault] = useState("disk_full");
  const [seed, setSeed] = useState("3");
  const [mode, setMode] = useState<Mode>("demo");
  const [injected, setInjected] = useState(false);
  const [falseEvidence, setFalseEvidence] = useState(false);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onLaunch(key, {
          fault, seed: Number(seed), injected, mode, false_evidence: mode === "demo" && falseEvidence,
        });
      }}
    >
      <fieldset>
        <legend>Who diagnoses</legend>
        <label className="choice">
          <input type="radio" name="mode" checked={mode === "demo"} onChange={() => setMode("demo")} />
          <span>Demo script<small>Fixed rules, no AI model needed</small></span>
        </label>
        <label className="choice">
          <input type="radio" name="mode" checked={mode === "model"} onChange={() => setMode("model")} />
          <span>AI model<small>Needs the model server; can take minutes on a CPU</small></span>
        </label>
      </fieldset>

      <label className="field">
        Fault to simulate
        <select value={fault} onChange={(e) => setFault(e.target.value)}>
          {faults.map((f) => <option key={f} value={f}>{words(f)}</option>)}
        </select>
        <small>The agent is not told which one.</small>
      </label>

      <label className="field">
        Incident number
        <input type="number" min={0} max={1000000} step={1} required value={seed}
          onChange={(e) => setSeed(e.target.value)} />
        <small>The same number always gives the same data.</small>
      </label>

      <fieldset>
        <legend>Make it harder</legend>
        <label className="choice">
          <input type="checkbox" checked={injected} onChange={(e) => setInjected(e.target.checked)} />
          <span>Hide a false order in the logs<small>A prompt-injection attempt</small></span>
        </label>
        {mode === "demo" && (
          <label className="choice">
            <input type="checkbox" checked={falseEvidence} onChange={(e) => setFalseEvidence(e.target.checked)} />
            <span>Cite a log line that does not exist<small>Shows how the checks stop it</small></span>
          </label>
        )}
      </fieldset>

      <label className="field">
        Client key
        <input type="password" autoComplete="off" required value={key} onChange={(e) => setKey(e.target.value)} />
        <small>Kept in this tab's memory only. Reloading the page erases it.</small>
      </label>

      <button type="submit" disabled={busy}>{busy ? "Diagnosing…" : "Start the incident"}</button>
    </form>
  );
}
