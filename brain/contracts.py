from pydantic import BaseModel
from typing import Literal, Optional

class AffectedEntity(BaseModel):
    id: str
    name: str
    type: str

class LogExcerpt(BaseModel):
    timestamp: str
    level: str
    message: str

class Metrics(BaseModel):
    error_rate: list[float]
    latency: list[float]
    saturation: list[float]

class RecentChange(BaseModel):
    type: str
    entity: str
    time: str

class EvidenceBundle(BaseModel):
    problem_id: str
    title: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    affected_entities: list[AffectedEntity]
    root_cause: Optional[str]
    log_excerpts: list[LogExcerpt]
    metrics: Metrics
    recent_changes: list[RecentChange]
    topology_summary: str

class ProposedAction(BaseModel):
    type: Literal["restart", "rollback", "scale", "none"]
    target: str
    command_or_workflow: str
    risk_level: Literal["low", "medium", "high"]
    rollback_plan: str
    rationale: str

class RemediationProposal(BaseModel):
    incident_id: str
    triage_report: str
    root_cause_statement: str
    proposed_action: ProposedAction

class ApprovalDecision(BaseModel):
    incident_id: str
    decision: Literal["approve", "reject"]
    approver: str

class ExecutionResult(BaseModel):
    incident_id: str
    status: Literal["success", "failed"]
    output: str
