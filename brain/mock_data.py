from brain.contracts import (
    EvidenceBundle, AffectedEntity, LogExcerpt, Metrics, RecentChange
)

MOCK_EVIDENCE = EvidenceBundle(
    problem_id="P-20240530-001",
    title="High failure rate on checkout-service",
    severity="HIGH",
    affected_entities=[
        AffectedEntity(id="SERVICE-ABC123", name="checkout-service", type="SERVICE"),
        AffectedEntity(id="SERVICE-DEF456", name="payment-gateway", type="SERVICE"),
    ],
    root_cause="Recent deployment of checkout-service v2.3.1 introduced a null pointer exception in the order processing handler.",
    log_excerpts=[
        LogExcerpt(timestamp="2024-05-30T14:01:22Z", level="ERROR", message="NullPointerException at OrderHandler.process() line 142"),
        LogExcerpt(timestamp="2024-05-30T14:01:23Z", level="ERROR", message="HTTP 500 returned to client — /api/checkout/submit"),
        LogExcerpt(timestamp="2024-05-30T14:01:24Z", level="ERROR", message="Circuit breaker OPEN on payment-gateway dependency"),
    ],
    metrics=Metrics(
        error_rate=[0.01, 0.02, 0.01, 0.78, 0.91, 0.89],
        latency=[120.0, 118.0, 125.0, 3200.0, 4100.0, 3900.0],
        saturation=[45.0, 46.0, 44.0, 47.0, 52.0, 55.0]
    ),
    recent_changes=[
        RecentChange(type="deployment", entity="checkout-service", time="2024-05-30T13:55:00Z")
    ],
    topology_summary="checkout-service is upstream of payment-gateway. A failure here affects all users attempting to complete a purchase."
)
