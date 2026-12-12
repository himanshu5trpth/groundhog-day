"""Typed domain models for Groundhog Day's 4R case-based learning loop."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class EnvironmentSpec:
    """Normalized execution environment snapshot."""

    os_name: str = "linux"
    python_version: str = "3.12.4"
    schema_version: str = "2.1.0"
    component_versions: dict[str, str] = field(default_factory=dict)
    flags: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TriggerHyperedge:
    """Multi-way hyperedge linking symptom, component, and environment keys."""

    error_class: str
    component: str
    component_version: str
    symptom_tokens: list[str]
    env_keys: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ApplicabilityCondition:
    """Symbolic applicability constraints for a remedy."""

    python_range: str = ">=3.8"
    schema_range: str = ">=1.0.0"
    component_range: str = ">=0.0.0"
    allowed_os: list[str] = field(default_factory=lambda: ["linux", "windows", "macos"])
    required_flags: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class RemedyAttempt:
    """Candidate or verified repair procedure."""

    remedy_id: str
    title: str
    steps: list[str]
    applicability: ApplicabilityCondition
    parameters: dict[str, str] = field(default_factory=dict)
    verified: bool = False
    outcome: str = "pending"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


@dataclass(slots=True)
class FailureCase:
    """Structured incident record stored in the Oops Archive."""

    case_id: str
    title: str
    raw_trace: str
    symptom_signature: str
    error_class: str
    environment: EnvironmentSpec
    component: str
    component_version: str
    hyperedge: TriggerHyperedge
    root_cause_status: str
    attempts: list[RemedyAttempt] = field(default_factory=list)
    verified_remedy: RemedyAttempt | None = None
    created_at: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ConstraintVerdict:
    """Lesson Court symbolic unification & semver decision."""

    case_id: str
    remedy_id: str
    accepted: bool
    reasons: list[str]
    checked_constraints: dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class MatchCandidate:
    """Ranked historical case match with similarity breakdown and court verdict."""

    case: FailureCase
    total_score: float
    lexical_score: float
    structural_score: float
    component_score: float
    verdict: ConstraintVerdict
    adapted_steps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case": self.case.to_dict(),
            "total_score": round(self.total_score, 4),
            "lexical_score": round(self.lexical_score, 4),
            "structural_score": round(self.structural_score, 4),
            "component_score": round(self.component_score, 4),
            "verdict": self.verdict.to_dict(),
            "adapted_steps": list(self.adapted_steps),
        }


@dataclass(slots=True)
class VerificationReceipt:
    """Pre/post execution proof confirming a remedy actually resolved the failure."""

    receipt_id: str
    case_id: str
    remedy_id: str
    pre_exit_code: int
    post_exit_code: int
    pre_signature: str
    post_signature: str
    passed: bool
    digest: str
    verified_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class BacktestReport:
    """Historical backtest metrics for a candidate PreventionRule."""

    rule_id: str
    true_positives: int
    false_negatives: int
    false_positives: int
    true_negatives: int
    precision: float
    recall: float
    false_positive_rate: float
    gate_passed: bool
    gate_reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PreventionRule:
    """Advisory pre-flight guard synthesized from verified cases."""

    rule_id: str
    source_case_id: str
    title: str
    pattern_tokens: list[str]
    error_class: str
    applicability: ApplicabilityCondition
    advice: str
    status: str  # draft | active | retired
    backtest: BacktestReport | None = None
    recurrence_count: int = 0
    total_checks: int = 0
    staleness_score: float = 0.0
    retired_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class RelapseRecord:
    """Relapse Tracker observation for a rule or case."""

    rule_id: str
    case_id: str
    recurred: bool
    false_alarm: bool
    relapse_rate: float
    staleness_score: float
    action_taken: str
    recorded_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ActionIntent:
    """Digest-bound intent gate for any mutating operation."""

    action: str
    target: str
    payload_digest: str
    dry_run: bool
    approved: bool
    reason: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class CaseLearningDossier:
    """Complete 4R Case-Learning Dossier payload for reports and UI."""

    incident_title: str
    incident_case: FailureCase
    matches: list[MatchCandidate]
    winning_candidate: MatchCandidate | None
    verification_receipt: VerificationReceipt | None
    synthesized_rule: PreventionRule | None
    relapse_records: list[RelapseRecord] = field(default_factory=list)
    summary_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "incident_title": self.incident_title,
            "incident_case": self.incident_case.to_dict(),
            "matches": [m.to_dict() for m in self.matches],
            "winning_candidate": (
                self.winning_candidate.to_dict() if self.winning_candidate else None
            ),
            "verification_receipt": (
                self.verification_receipt.to_dict() if self.verification_receipt else None
            ),
            "synthesized_rule": (
                self.synthesized_rule.to_dict() if self.synthesized_rule else None
            ),
            "relapse_records": [r.to_dict() for r in self.relapse_records],
            "summary_note": self.summary_note,
        }
