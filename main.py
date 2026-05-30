import os
import sys
import google.generativeai as genai

from brain.mock_data import MOCK_EVIDENCE
from brain.agent.agent import build_graph, run_until_approval, resume_after_approval


def main():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: Set your GEMINI_API_KEY first.")
        print("  export GEMINI_API_KEY=your_key_here")
        sys.exit(1)

    genai.configure(api_key=api_key)

    print("\n" + "="*60)
    print("  SENTINEL — Autonomous SRE Agent")
    print("="*60)
    print(f"\nIncident: {MOCK_EVIDENCE.title}")
    print(f"Severity: {MOCK_EVIDENCE.severity}\n")

    graph = build_graph()
    proposal = run_until_approval(graph, MOCK_EVIDENCE, MOCK_EVIDENCE.problem_id)

    if not proposal:
        print("ERROR: No proposal generated.")
        sys.exit(1)

    print("\n" + "="*60)
    print("TRIAGE REPORT")
    print("="*60)
    print(proposal.triage_report)
    print("\nPROPOSED ACTION")
    print(f"  Type:    {proposal.proposed_action.type}")
    print(f"  Target:  {proposal.proposed_action.target}")
    print(f"  Command: {proposal.proposed_action.command_or_workflow}")
    print(f"  Risk:    {proposal.proposed_action.risk_level.upper()}")
    print(f"  Rollback: {proposal.proposed_action.rollback_plan}")
    print("="*60)

    while True:
        choice = input("\nApprove or reject? [approve/reject]: ").strip().lower()
        if choice in ("approve", "reject"):
            break

    approver = input("Your name: ").strip() or "anonymous"
    decision = {"decision": choice, "approver": approver}

    print(f"\n{choice.upper()}ED. Resuming...\n")
    final = resume_after_approval(graph, decision, MOCK_EVIDENCE.problem_id)

    print("\n" + "="*60)
    print("SENTINEL COMPLETE")
    print("="*60)
    print(f"  Recovered: {final.get('recovered')}")
    print(f"  Summary:   {final.get('verification_summary')}")
    print("="*60)


if __name__ == "__main__":
    main()
