import { useState } from "react";
import { decide, getAction, type Action, type Decision } from "./api";
import { words } from "./LaunchForm";

/** The operator key lives in this component only, and is erased after the decision. */
export function Approval({ actionId }: { actionId: string }) {
  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const [action, setAction] = useState<Action | null>(null);
  const [done, setDone] = useState<Decision | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function attempt(work: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const answer = (choice: "approve" | "reject") => attempt(async () => {
    setDone(await decide(key, action!, name.trim(), choice));
    setKey("");
  });

  return (
    <section aria-labelledby="approval" className="approval">
      <h3 id="approval">Operator decision</h3>
      <div role="status">
        {done && (
          <p className="outcome">
            {done.result === "rejected"
              ? <><strong>Rejected.</strong> Nothing was run, and this request cannot be used again.</>
              : <><strong>Approved.</strong> {words(done.action)} on {done.target} was simulated. No real system was touched.</>}
          </p>
        )}
      </div>
      {!done && !action && (
        <form onSubmit={(e) => { e.preventDefault(); void attempt(async () => setAction(await getAction(key, actionId))); }}>
          <p>Nothing runs until an operator reads the exact action and decides.</p>
          <div className="pair">
            <label className="field">Operator key
              <input type="password" autoComplete="off" required value={key} onChange={(e) => setKey(e.target.value)} />
            </label>
            <label className="field">Your name
              <input autoComplete="off" required maxLength={80} pattern=".*\S.*" value={name}
                onChange={(e) => setName(e.target.value)} />
            </label>
          </div>
          <button type="submit" disabled={busy}>Show the exact action</button>
        </form>
      )}
      {!done && action && (
        <>
          <dl>
            <dt>Action</dt><dd>{words(action.action)}</dd>
            <dt>Target</dt><dd><code>{action.target}</code></dd>
            <dt>Expires</dt><dd>{new Date(action.expires * 1000).toLocaleTimeString("en-CA")}</dd>
            <dt>Fingerprint</dt><dd><code>{action.digest}</code></dd>
          </dl>
          <p className="note">Your decision is bound to this fingerprint and works once.</p>
          <div className="buttons">
            <button type="button" disabled={busy} onClick={() => void answer("approve")}>Approve and simulate</button>
            <button type="button" className="secondary" disabled={busy} onClick={() => void answer("reject")}>Reject</button>
          </div>
        </>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}
