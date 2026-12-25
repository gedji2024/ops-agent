import type { Run, ToolSpan } from "./api";

const TITLES: Record<string, string> = {
  get_metrics: "Read the metrics",
  get_logs: "Read the logs",
  compare_rack: "Compared the rack neighbours",
  search_runbooks: "Searched the runbooks",
  submit_diagnosis: "Submitted a diagnosis",
};
const METRIC = /^(\w+): (\S+) (HIGH|LOW|normal) \((\S+), (\S+)\)$/;

function Output({ span }: { span: ToolSpan }) {
  const rows = span.name === "get_metrics" ? span.result.split("\n").map((l) => METRIC.exec(l)).filter((m) => !!m) : [];
  if (!rows.length) return <pre tabIndex={0} aria-label={`Output of ${span.name}`}>{span.result}</pre>;
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Metrics">
      <table>
        <thead><tr><th>Metric</th><th>Now</th><th>Level</th><th>1 h ago</th><th>Usual</th></tr></thead>
        <tbody>
          {rows.map(([, name, now, level, before, usual]) => (
            <tr key={name} className={level === "normal" ? undefined : "odd"}>
              <th scope="row">{name}</th><td>{now}</td><td>{level}</td><td>{before}</td><td>{usual}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Steps({ run }: { run: Run }) {
  const tools = run.trace.filter((s) => s.type === "tool");
  return (
    <section aria-labelledby="steps">
      <h3 id="steps">What the {run.mode === "demo" ? "script" : "agent"} did</h3>
      {tools.length === 0 && <p>No tool was called.</p>}
      <ol className="steps">
        {tools.map((s, i) => (
          <li key={i}>
            <details open={s.name === "get_metrics" || s.name === "get_logs"}>
              <summary>
                {TITLES[s.name] ?? "Called an unknown tool"} <code>{s.name}</code>
              </summary>
              {s.name === "submit_diagnosis"
                ? <p>The answer then went through the checks. The result is above.</p>
                : <>
                    <p className="args"><code>{JSON.stringify(s.args)}</code></p>
                    <Output span={s} />
                    {s.result.length >= 600 && <p className="note">Shortened to 600 characters in the trace.</p>}
                  </>}
            </details>
          </li>
        ))}
      </ol>
      <p className="note">
        {run.mode === "demo"
          ? "Demo script: no AI model was called and no token was used."
          : `${run.usage.llm_calls} model calls, ${run.usage.prompt_tokens + run.usage.completion_tokens} tokens, ${run.usage.latency_s} s.`}
      </p>
    </section>
  );
}
