# Sentinel — Autonomous SRE Agent (Dynatrace Track)

> Working title, rename freely. A self-triaging incident agent that watches an app through Dynatrace, investigates failures on its own, drafts a fix, and waits for a human to approve before touching anything.

---

## 1. What we're building (one paragraph)

When the monitored app degrades or crashes, Sentinel wakes up, pulls the relevant logs, metrics, and topology from Dynatrace, figures out the root cause, and writes two things: a structured triage report and a concrete proposed fix (a runbook with the exact action to take). It posts both to a dashboard and pings the on-call human. Nothing runs in production until a person clicks **Approve**. After the fix runs, Sentinel re-checks the metrics and reports whether the incident actually recovered. The whole loop is "diagnose, propose, wait for go-ahead, execute, verify."

---

## 2. The core loop

This is the heart of the demo. Six stages:

1. **Detect** — A Dynatrace problem opens (Davis AI), or a DQL check over the logs/metrics fires. A trigger wakes the agent (webhook from a Dynatrace Workflow, or the agent polling the Problems API via MCP).
2. **Investigate** — The agent calls Dynatrace MCP tools: fetch the problem, root cause, affected entities, incident-relevant log lines, recent metrics, and the topology / blast radius.
3. **Diagnose and propose** — The agent reasons over that evidence and produces a triage report plus a proposed remediation action, each tagged with a risk level and a rollback plan.
4. **Alert and wait** — Report and proposed fix land on the dashboard and in Slack. A human reviews. Execution is blocked here.
5. **Execute on approval** — On approval, the agent triggers the action (restart a pod, roll back a deploy, scale a service) through a Dynatrace Workflow step or a direct adapter.
6. **Verify and close** — The agent re-queries Dynatrace, confirms recovery (or escalates if not), and updates the report.

---

## 3. Dynatrace building blocks (and how we use each)

| Dynatrace piece | What it gives us | Who owns it |
|---|---|---|
| **MCP Server** | The agent's tool interface. Query logs, fetch problems, get root cause, run DQL, read topology, forecast. Auth via platform token. | A |
| **Grail + DQL** | The query layer over all logs/metrics. We write DQL to pull incident evidence. | A |
| **Davis AI / CoPilot** | Causal root-cause analysis and a starting remediation suggestion we can build on. | A feeds it, B reasons over it |
| **Smartscape** | Topology / dependency map, used for blast-radius reasoning. | A pulls, B uses |
| **Workflows (AutomationEngine)** | The execution engine. Has a native approval step that pauses for a human, and actions that call kubectl / Ansible / AWS SSM / GitHub Actions. | C |

Architecture in one line: **our custom LLM agent (the brain) + Dynatrace MCP server (the senses) + Dynatrace Workflows (the hands, gated by approval).**

---

## 4. Tech stack (assumption — confirm or change)

- **Agent + integration:** Python.
- **Agent orchestration:** an LLM tool-use loop. Consider LangGraph because its interrupt / checkpoint feature maps cleanly onto "pause and wait for human approval." A plain Anthropic or OpenAI tool-use loop also works if we want less framework.
- **MCP client:** connect to the Dynatrace MCP server (hosted SSE/streamable-http endpoint, or the OSS Node.js stdio server) using a platform token.
- **Approval dashboard:** Streamlit for speed, or Next.js/React for a more polished demo. Pick based on role C's comfort.
- **Notifications:** Slack.
- **Execution targets:** a containerized demo app on Kubernetes (kubectl actions) or Docker.

If your real stack differs (for example you're stronger in TypeScript, or want a Next.js app), say so and the role split below still holds — only the tooling inside each role changes.

---

## 5. The three roles

The split is three vertical slices with clean contracts between them (defined in section 6), so all three can build in parallel against mocked inputs from day one.

### Person A — Dynatrace Integration and Data Layer ("Senses")

Owns everything that talks to the real tenant and turns raw Dynatrace data into a clean evidence bundle the agent can reason over.

Responsibilities:
- Stand up the MCP connection: generate the platform token, set the right scopes, confirm the agent can call MCP tools end to end against the live tenant.
- Build the **trigger**: detect that a problem has opened and wake the agent (webhook from a Dynatrace Workflow is the simplest; polling the Problems endpoint is the fallback).
- Write the DQL library: queries that, given a problem or entity, return the incident-relevant logs, the error-rate / latency / saturation metrics, and recent change events.
- Build the **context fetcher**: a single function that takes a problem ID and returns a structured `EvidenceBundle` (schema in section 6). This is A's main deliverable and the contract B depends on.
- Pull root cause and topology (affected entities, dependencies) for blast-radius context.

Day-one task: get one real MCP call working and returning data. Everything else builds on that.

### Person B — Agent Core and Reasoning ("Brain")

Owns the agent loop, the prompting, and the logic that turns evidence into a report and a proposed fix.

Responsibilities:
- Build the agent loop / state machine: receive an `EvidenceBundle`, reason, emit a `RemediationProposal`, then move to a "waiting for approval" state, then trigger execution on approval, then verify.
- Engineer the prompts that produce: (a) a clear triage report (what broke, root cause, blast radius, evidence), and (b) a concrete remediation proposal with an action type, target, the exact command/workflow, a **risk level**, and a **rollback plan**.
- Implement the approval gate: the agent must hard-stop and never execute without an explicit approval signal. (LangGraph `interrupt` is built for this.)
- Implement the verification step: after C reports the action ran, query health again and decide recovered vs escalate.
- Define a small action vocabulary with C (restart, rollback, scale) so proposals map to things C can actually execute.

Day-one task: build the loop against a hardcoded mock `EvidenceBundle` so you're not blocked on A.

### Person C — Remediation Executor, Approval UI, and Demo ("Hands + Face")

Owns the action layer, the human-in-the-loop interface, and the thing the judges actually watch.

Responsibilities:
- Build the **execution adapters**: take a `RemediationProposal` action and run it. For the MVP, one action done well (for example `kubectl rollout restart` or rolling back a deployment). Either call a Dynatrace Workflow that wraps the action, or run it directly. Always report success/failure back to B.
- Build the **approval dashboard**: shows the open incident, the triage report, the proposed fix with its risk level, and Approve / Reject buttons. On approve, signal B. Show the post-fix verification result.
- Wire up Slack notifications (incident opened, fix proposed, fix applied, recovered).
- Build the **demo testbed**: a small app monitored by Dynatrace OneAgent with a way to inject failures on demand (kill a pod, spike CPU, ship a bad deploy, force 5xx). This is what we break live on stage.
- Own the final demo script and pitch.

Day-one task: deploy the testbed app under Dynatrace monitoring (pair with A on instrumentation) and confirm you can break it and see the problem appear in Dynatrace.

---

## 6. Interface contracts (build these first — they unblock parallel work)

Agree these JSON shapes on day one. Then A, B, and C each mock the others and work independently.

**A → B: `EvidenceBundle`**
```json
{
  "problem_id": "string",
  "title": "string",
  "severity": "string",
  "affected_entities": [{"id": "string", "name": "string", "type": "string"}],
  "root_cause": "string (from Davis, or null)",
  "log_excerpts": [{"timestamp": "...", "level": "ERROR", "message": "..."}],
  "metrics": {"error_rate": [], "latency": [], "saturation": []},
  "recent_changes": [{"type": "deployment", "entity": "...", "time": "..."}],
  "topology_summary": "string"
}
```

**B → C: `RemediationProposal`**
```json
{
  "incident_id": "string",
  "triage_report": "markdown string (human-readable)",
  "root_cause_statement": "string",
  "proposed_action": {
    "type": "restart | rollback | scale | none",
    "target": "string (entity / deployment / pod)",
    "command_or_workflow": "string",
    "risk_level": "low | medium | high",
    "rollback_plan": "string",
    "rationale": "string"
  }
}
```

**C → B: `ApprovalDecision`**
```json
{ "incident_id": "string", "decision": "approve | reject", "approver": "string" }
```

**C → B: `ExecutionResult`** (after the action runs)
```json
{ "incident_id": "string", "status": "success | failed", "output": "string" }
```

---

## 7. Shared setup (Day 0 / before the clock)

- Confirm tenant access, create the platform token, agree on scopes.
- C + A: deploy the demo app, install OneAgent, confirm failures show up as Dynatrace problems.
- Everyone: agree on the four contracts in section 6, set up the repo, decide the one MVP failure scenario.

---

## 8. Scope

### MVP (must demo)
One failure type, one full loop: a service crashes or starts throwing 5xx, the agent pulls logs + root cause via MCP, writes a triage report, proposes "restart the pod" (or "roll back the deploy"), shows it on the dashboard, a human approves, the action runs, and the agent confirms recovery.

### Stretch (in priority order)
1. Risk tiers driving the proposal (low-risk fixes flagged as safer).
2. A second and third failure type / remediation action.
3. Native Dynatrace Workflow approval step instead of (or alongside) our dashboard.
4. Auto-generated post-incident summary doc.
5. A confidence score on the diagnosis, and pulling in Dynatrace troubleshooting guides.

---

## 9. Timeline (several days — scale the day count to fit)

**Day 1 — Foundations and contracts.** Day 0 setup done. Contracts locked. A: first real MCP call returning data. B: agent loop running against a mock bundle. C: testbed deployed and breakable, dashboard skeleton up.

**Day 2 — Vertical slices.** A: full `EvidenceBundle` from a real problem. B: report + proposal generation working on real evidence. C: one execution adapter working, dashboard renders a proposal with Approve/Reject.

**Day 3 — Integration.** Wire A → B → C end to end on the real testbed. First full loop: break the app, watch the agent diagnose, approve, watch it fix, confirm recovery. Expect this to be where the time goes. Leave the afternoon for it.

**Day 4 — Polish and demo.** Slack notifications, verification step solid, one stretch goal, rehearse the live demo at least twice. Lock the pitch.

Integration checkpoints: end of Day 1 (contracts agreed and mocks pass), midday Day 3 (first end-to-end run). If the Day 3 checkpoint slips, cut stretch goals, not the MVP loop.

---

## 10. What wins the Dynatrace track

- A live, end-to-end loop on a real tenant beats a polished mock. Break something on stage and let the agent handle it.
- Lean hard on the safety story: the agent never acts alone, every fix carries a risk level and a rollback, and a human approves. This is the supervised-autonomy narrative Dynatrace itself sells.
- Show genuine MCP usage (logs, problems, root cause, DQL) rather than scraping the UI. Judges on this track know the platform.
- Make the triage report readable. A clear "here's what broke, here's why, here's the fix" is the moment that lands.

---

## 11. Risks and gotchas

- **Platform token scopes.** Wrong scopes will silently block MCP calls. A should nail this on Day 1, not Day 3.
- **Executing real actions safely.** Keep the demo workload disposable. Never point the executor at anything you can't afford to break.
- **The approval gate must be a hard stop.** Don't let the agent "helpfully" act before approval. Test the reject path explicitly.
- **Integration is the time sink.** The three slices are easy alone and slow to connect. The contracts in section 6 exist to limit that pain. Honor them.
- **MCP transport choice.** Hosted (SSE / streamable-http) vs OSS (Node.js stdio) changes setup. Pick early.
- **Don't over-build the dashboard.** It's the face, not the product. Function over polish until the loop works.

---

## 12. Open decisions to lock on Day 0

- [ ] Hosted MCP server or OSS Node.js server?
- [ ] Execution via Dynatrace Workflow, or direct adapter (kubectl/script)?
- [ ] MVP failure scenario: crashed pod, bad deploy, or CPU/memory saturation?
- [ ] Dashboard: Streamlit (fast) or Next.js (polished)?
- [ ] LangGraph or a plain tool-use loop for the agent?
- [ ] Who is A, who is B, who is C? (Map to your real strengths.)
