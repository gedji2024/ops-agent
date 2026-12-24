import { useEffect, useRef, useState } from "react";
import { getFaults, launch, type Launch, type Run, type Status } from "./api";
import { Approval } from "./Approval";
import { LaunchForm, words } from "./LaunchForm";
import { Steps } from "./Steps";

const STATUS: Record<Status, [string, string]> = {
  awaiting_approval: ["Waiting for an operator", "The checks accepted the answer. The action has not run."],
  needs_human_review: ["Sent to a person", "The checks refused the answer. No action was created."],
  closed: ["Closed without action", "The checks accepted the answer: nothing to do."],
};

function Result({ run, injected }: { run: Run; injected: string }) {
  const [title, text] = STATUS[run.status];
  return (
    <>
      <section aria-labelledby="diagnosis">
        <p className={`status ${run.status}`}>{title}</p>
        <h3 id="diagnosis">{run.fault ? words(run.fault) : "No diagnosis"}</h3>
        <p>{text}</p>
        {run.problems.length > 0 && (
          <><h4>Why it was refused</h4><ul className="problems">{run.problems.map((p) => <li key={p}>{p}</li>)}</ul></>
        )}
        <dl>
          <dt>Alarm</dt><dd>{run.alarm}</dd>
          <dt>Evidence given</dt><dd>{run.evidence || "none"}</dd>
          <dt>Runbook</dt><dd>{run.runbook ?? "none"}</dd>
          <dt>Proposed action</dt><dd>{run.action ? words(run.action) : "none"}</dd>
          <dt>Simulated fault</dt>
          <dd>{words(injected)}: the diagnosis is <strong>{run.fault === injected ? "right" : "wrong"}</strong></dd>
        </dl>
      </section>
      {run.action_id && <Approval key={run.action_id} actionId={run.action_id} />}
      <Steps run={run} />
    </>
  );
}

export function App() {
  const [faults, setFaults] = useState<string[]>([]);
  const [shown, setShown] = useState<{ run: Run; injected: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => { getFaults().then(setFaults, (e: Error) => setError(e.message)); }, []);
  useEffect(() => { if (shown) heading.current?.focus(); }, [shown]);

  async function start(key: string, body: Launch) {
    setBusy(true);
    setError("");
    setShown(null);
    try {
      setShown({ run: await launch(key, body), injected: body.fault });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <a className="skip" href="#result">Skip to the result</a>
      <header>
        <h1>ops-agent</h1>
        <p>Diagnoses a simulated data-center incident, then waits for a person. All data is synthetic and no action is real.</p>
      </header>
      <main>
        <section className="launch" aria-labelledby="launch">
          <h2 id="launch">New incident</h2>
          <LaunchForm faults={faults} busy={busy} onLaunch={(k, b) => void start(k, b)} />
        </section>
        <div className="result" id="result">
          <h2 tabIndex={-1} ref={heading}>{shown ? `Incident on ${shown.run.host}` : "Result"}</h2>
          {shown?.run.mode === "demo" && (
            <p className="demo"><strong>Demo mode, no AI model.</strong> A script follows fixed rules. The tools, checks and approval are the real ones.</p>
          )}
          {error && <p role="alert" className="error">{error}</p>}
          <div role="status">{busy && <p>Reading metrics, logs and runbooks…</p>}</div>
          {!shown && !busy && !error && <p className="empty">Start an incident to see each step, the evidence and the proposed action.</p>}
          {shown && <Result run={shown.run} injected={shown.injected} />}
        </div>
      </main>
      <footer>
        Personal project by Georges Djimefo Kapen, built with AI assistance.{" "}
        <a href="https://github.com/gedji2024/ops-agent">Code and measured results</a>
      </footer>
    </>
  );
}
