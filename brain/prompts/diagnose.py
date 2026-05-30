DIAGNOSE_PROMPT = """\
You are Sentinel, an autonomous SRE agent. Analyze this incident and produce:
1. A clear triage report for the on-call engineer
2. A concrete proposed remediation action

Never recommend executing anything automatically. A human must approve first.

PROBLEM ID: {problem_id}
TITLE: {title}
SEVERITY: {severity}
AFFECTED ENTITIES:
{affected_entities}
ROOT CAUSE (Davis AI): {root_cause}
RECENT CHANGES:
{recent_changes}
ERROR LOGS:
{log_excerpts}
METRICS:
  Error rate: {error_rate}
  Latency ms: {latency}
  Saturation: {saturation}
TOPOLOGY:
{topology_summary}

Respond in this EXACT JSON format (no markdown, no extra text):
{{
  "triage_report": "<markdown: what broke, root cause, blast radius>",
  "root_cause_statement": "<one clear sentence>",
  "proposed_action": {{
    "type": "<restart | rollback | scale | none>",
    "target": "<service name>",
    "command_or_workflow": "<exact command>",
    "risk_level": "<low | medium | high>",
    "rollback_plan": "<what to do if this fails>",
    "rationale": "<why this action>"
  }}
}}
"""

VERIFY_PROMPT = """\
You are Sentinel verifying whether a fix worked.

INCIDENT ID: {incident_id}
ACTION TAKEN: {action_taken}
EXECUTION RESULT: {execution_result}
POST-FIX METRICS:
  Error rate: {error_rate}
  Latency: {latency}
  Saturation: {saturation}

Respond in this EXACT JSON format:
{{
  "recovered": true or false,
  "confidence": "<high | medium | low>",
  "summary": "<2-3 sentences on what you observed>",
  "escalate": true or false,
  "escalation_reason": "<only if escalate is true, otherwise null>"
}}
"""

def build_diagnose_prompt(bundle) -> str:
    entities = "\n".join(f"  - {e.name} ({e.type})" for e in bundle.affected_entities)
    changes = "\n".join(f"  - [{c.time}] {c.type} on {c.entity}" for c in bundle.recent_changes) or "  None"
    logs = "\n".join(f"  [{l.timestamp}] {l.level}: {l.message}" for l in bundle.log_excerpts)
    return DIAGNOSE_PROMPT.format(
        problem_id=bundle.problem_id,
        title=bundle.title,
        severity=bundle.severity,
        affected_entities=entities,
        root_cause=bundle.root_cause or "Not determined",
        recent_changes=changes,
        log_excerpts=logs,
        error_rate=bundle.metrics.error_rate,
        latency=bundle.metrics.latency,
        saturation=bundle.metrics.saturation,
        topology_summary=bundle.topology_summary,
    )
