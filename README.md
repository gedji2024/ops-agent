# ops-agent

![ci](https://github.com/gedji2024/ops-agent/actions/workflows/ci.yml/badge.svg)

An LLM agent that diagnoses simulated data-center incidents from telemetry, logs and runbooks, then proposes one action that a person must approve.

Personal project, built with AI assistance. All incidents are synthetic and all actions are simulated.

## How it works

```
alarm -> agent loop (LangGraph) -> checks in code -> human approval -> simulated action
            | get_metrics           | runbook was retrieved
            | get_logs              | fault and action match it
            | compare_rack          | action allowed, host in scope
            | search_runbooks       | evidence found in the data read
              (embeddings + FAISS)
```

- **The model has no authority.** It can only read the hosts of its incident and submit an answer. Eight actions are allowed, and each needs one approval that is bound to its exact content, expires, and works once.
- **Unsupported answers go to a person.** The cited runbook must have been retrieved, the fault and action must match it, and quoted logs and values must come from the data the agent read. This does not prove that the diagnosis is right.
- **Every run is traced:** tool calls, latency, tokens and estimated cost, as JSON lines and Prometheus metrics.
- **Any OpenAI-compatible model works**, including Azure OpenAI. The default is a local open-weight model, so no paid API is needed.
- **Runbook search is also an MCP server:** `python -m ops_agent.mcp_server`.

## Results

30 new held-out synthetic incidents, Qwen3-4B (Q4_K_M) on 4 CPU cores, all checks active:

| Approach | Correct diagnosis (95% CI) | Wrong but accepted by the checks | Median time | Mean tokens |
|---|---|---|---|---|
| Fixed rules, no LLM | 28/30 (79–98%) | n/a | 0.0 s | 0 |
| One LLM call with all context | 24/30 (63–90%) | 2 | 24.7 s | 864 |
| Tool-calling agent | 25/30 (66–93%) | 5 | 39.8 s | 4826 |

**On this data, simple rules win and the agent is not clearly better than one LLM call.** The incidents were written together with the runbooks, which favours rules. The evidence check was added after a first test set, where the agent had invented a log line. On these new incidents it stopped no wrong answer and sent one correct answer to a person; paraphrased false evidence still passes. That is why every action needs human approval. Both test sets and all errors: [docs/RESULTATS.md](docs/RESULTATS.md).

## Run it

Python 3.11+ and a [llama.cpp](https://github.com/ggml-org/llama.cpp) server. The results above come from a machine with 8 GB of RAM.

```bash
pip install -e ".[dev]"
pytest                       # no model needed

llama-server -hf Qwen/Qwen3-4B-GGUF:Q4_K_M -c 8192 -np 1 --jinja --cache-ram 0 --port 8080

export LLM_DISABLE_THINKING=1 CLIENT_API_KEY=client OPERATOR_API_KEY=operator
uvicorn ops_agent.api:app
curl -X POST localhost:8000/demo/incidents -H "x-api-key: client" \
  -H "content-type: application/json" -d '{"fault": "disk_full", "seed": 3}'
```

To approve, read the action with the operator key at `GET /actions/{id}`, then post its `digest` and your name to `/actions/{id}/approve`.

Evaluate again: `python -m evals.run --split test2 --systems rules one_shot_rag agent --out evals/results/mine.json`

## Not done yet

- No real incident data.
- The Azure deployment has not been tried. CI compiles the Bicep file, then builds and starts the Docker image.
- Approvals are kept in memory unless `APPROVAL_DB` is set. Operators share one key.

Deployment steps and detailed results are in `docs/` (in French).

MIT license.
