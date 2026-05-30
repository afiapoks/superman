import json
import os
from typing import Annotated, Optional
from typing_extensions import TypedDict

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt

import google.generativeai as genai

from brain.contracts import (
    EvidenceBundle, RemediationProposal, ProposedAction,
    ApprovalDecision, ExecutionResult
)
from brain.prompts.diagnose import build_diagnose_prompt, VERIFY_PROMPT


class SentinelState(TypedDict):
    evidence: Optional[EvidenceBundle]
    proposal: Optional[RemediationProposal]
    approval: Optional[dict]
    execution_result: Optional[dict]
    verification_summary: Optional[str]
    recovered: Optional[bool]
    error: Optional[str]
    logs: Annotated[list[str], lambda old, new: old + new]


def investigate(state: SentinelState) -> dict:
    bundle = state["evidence"]
    return {"logs": [
        f"[INVESTIGATE] Problem: {bundle.problem_id}",
        f"[INVESTIGATE] Severity: {bundle.severity}",
        f"[INVESTIGATE] Affected: {[e.name for e in bundle.affected_entities]}",
    ]}


def diagnose(state: SentinelState) -> dict:
    bundle = state["evidence"]
    prompt = build_diagnose_prompt(bundle)
    print("\n[DIAGNOSE] Calling Gemini...\n")
    model = genai.GenerativeModel("gemini-2.0-flash")
    response = model.generate_content(prompt)
    raw = response.text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    data = json.loads(raw.strip())
    proposal = RemediationProposal(
        incident_id=bundle.problem_id,
        triage_report=data["triage_report"],
        root_cause_statement=data["root_cause_statement"],
        proposed_action=ProposedAction(**data["proposed_action"]),
    )
    return {
        "proposal": proposal,
        "logs": [
            f"[DIAGNOSE] Root cause: {proposal.root_cause_statement}",
            f"[DIAGNOSE] Action: {proposal.proposed_action.type} on {proposal.proposed_action.target}",
            f"[DIAGNOSE] Risk: {proposal.proposed_action.risk_level}",
        ]
    }


def wait_for_approval(state: SentinelState) -> dict:
    proposal = state["proposal"]
    print("\n" + "="*60)
    print("SENTINEL PAUSED — WAITING FOR APPROVAL")
    print("="*60)
    decision = interrupt({"message": "Awaiting human approval", "proposal": proposal.model_dump()})
    return {
        "approval": decision,
        "logs": [f"[APPROVAL] {decision['decision']} by {decision['approver']}"]
    }


def execute(state: SentinelState) -> dict:
    approval = state["approval"]
    if approval["decision"] == "reject":
        return {"logs": ["[EXECUTE] Rejected. Standing down."], "recovered": False}
    proposal = state["proposal"]
    return {"logs": [
        f"[EXECUTE] Approved by {approval['approver']}.",
        f"[EXECUTE] Handing to Person C: {proposal.proposed_action.command_or_workflow}",
    ]}


def verify(state: SentinelState) -> dict:
    if state.get("approval") and state["approval"]["decision"] == "reject":
        return {"verification_summary": "Rejected — no verification needed.", "logs": ["[VERIFY] Skipped."]}
    bundle = state["evidence"]
    proposal = state["proposal"]
    prompt = VERIFY_PROMPT.format(
        incident_id=proposal.incident_id,
        action_taken=proposal.proposed_action.command_or_workflow,
        execution_result="Pod restarted successfully",
        error_rate=bundle.metrics.error_rate,
        latency=bundle.metrics.latency,
        saturation=bundle.metrics.saturation,
    )
    model = genai.GenerativeModel("gemini-2.0-flash")
    response = model.generate_content(prompt)
    raw = response.text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    data = json.loads(raw.strip())
    return {
        "recovered": data["recovered"],
        "verification_summary": data["summary"],
        "logs": [f"[VERIFY] Recovered: {data['recovered']} — {data['summary']}"]
    }


def should_execute(state: SentinelState) -> str:
    approval = state.get("approval", {})
    return "verify" if approval and approval.get("decision") == "reject" else "execute"


def build_graph():
    checkpointer = MemorySaver()
    graph = StateGraph(SentinelState)
    graph.add_node("investigate", investigate)
    graph.add_node("diagnose", diagnose)
    graph.add_node("wait_for_approval", wait_for_approval)
    graph.add_node("execute", execute)
    graph.add_node("verify", verify)
    graph.set_entry_point("investigate")
    graph.add_edge("investigate", "diagnose")
    graph.add_edge("diagnose", "wait_for_approval")
    graph.add_conditional_edges("wait_for_approval", should_execute, {"execute": "execute", "verify": "verify"})
    graph.add_edge("execute", "verify")
    graph.add_edge("verify", END)
    return graph.compile(checkpointer=checkpointer, interrupt_before=["wait_for_approval"])


def run_until_approval(graph, bundle: EvidenceBundle, thread_id: str = "incident-1"):
    config = {"configurable": {"thread_id": thread_id}}
    initial_state = {
        "evidence": bundle, "proposal": None, "approval": None,
        "execution_result": None, "verification_summary": None,
        "recovered": None, "error": None, "logs": [],
    }
    for event in graph.stream(initial_state, config):
        for node, output in event.items():
            if "logs" in output:
                for log in output["logs"]:
                    print(log)
    return graph.get_state(config).values.get("proposal")


def resume_after_approval(graph, decision: dict, thread_id: str = "incident-1"):
    config = {"configurable": {"thread_id": thread_id}}
    graph.update_state(config, {"approval": decision}, as_node="wait_for_approval")
    for event in graph.stream(None, config):
        for node, output in event.items():
            if "logs" in output:
                for log in output["logs"]:
                    print(log)
    return graph.get_state(config).values
