"""Neurosymbolic 4R Case-Based Reasoning engine for Groundhog Day."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Iterable

from .models import (
    ApplicabilityCondition,
    BacktestReport,
    CaseLearningDossier,
    ConstraintVerdict,
    EnvironmentSpec,
    FailureCase,
    MatchCandidate,
    PreventionRule,
    RelapseRecord,
    RemedyAttempt,
    TriggerHyperedge,
    VerificationReceipt,
)
from .policy import canonical_json


_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_ERROR_CLASS_RE = re.compile(r"\b([A-Z][A-Za-z0-9]+(?:Error|Exception|Warning|Failure))\b")
_COMPONENT_VER_RE = re.compile(r"\b([a-z][a-z0-9_-]{1,30})(?:==|>=|<=|@|\s+v?)(\d+\.\d+(?:\.\d+)?)\b")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _deterministic_id(prefix: str, seed_text: str) -> str:
    digest = hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:8].upper()
    return f"{prefix}-{digest}"


def tokenize(text: str) -> list[str]:
    """Extract normalized, deduplicated-preserving-order lexical tokens."""
    seen: set[str] = set()
    tokens: list[str] = []
    for tok in _TOKEN_RE.findall(text.lower()):
        if len(tok) >= 2 and tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    return tokens


def char_trigrams(text: str) -> set[str]:
    cleaned = re.sub(r"\s+", " ", text.lower().strip())
    if len(cleaned) < 3:
        return {cleaned} if cleaned else set()
    return {cleaned[i : i + 3] for i in range(len(cleaned) - 2)}


def jaccard_similarity(a: Iterable[str], b: Iterable[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def parse_semver(version: str) -> tuple[int, int, int]:
    """Parse a version string like '3.12.4', '2.1', or 'v1.0.0' into (major, minor, patch)."""
    cleaned = version.strip().lstrip("vV")
    parts = re.findall(r"\d+", cleaned)
    if not parts:
        return (0, 0, 0)
    nums = [int(p) for p in parts[:3]]
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def _match_single_constraint(ver: tuple[int, int, int], clause: str) -> bool:
    clause = clause.strip()
    if not clause or clause == "*":
        return True
    if clause.startswith("^"):
        base = parse_semver(clause[1:])
        upper = (base[0] + 1, 0, 0) if base[0] > 0 else (0, base[1] + 1, 0)
        return base <= ver < upper
    if clause.startswith("~"):
        base = parse_semver(clause[1:])
        upper = (base[0], base[1] + 1, 0)
        return base <= ver < upper
    if clause.endswith(".*"):
        prefix = clause[:-2]
        parts = [int(x) for x in prefix.split(".") if x.isdigit()]
        if len(parts) == 1:
            return ver[0] == parts[0]
        if len(parts) >= 2:
            return ver[0] == parts[0] and ver[1] == parts[1]
    for op in (">=", "<=", "!=", "==", ">", "<"):
        if clause.startswith(op):
            target = parse_semver(clause[len(op) :])
            if op == ">=":
                return ver >= target
            if op == "<=":
                return ver <= target
            if op == "!=":
                return ver != target
            if op == "==":
                return ver == target
            if op == ">":
                return ver > target
            if op == "<":
                return ver < target
    return ver == parse_semver(clause)


def satisfies_semver_range(version: str, range_expr: str) -> bool:
    """Evaluate a comma-separated semver constraint expression without eval."""
    if not range_expr or range_expr.strip() == "*":
        return True
    ver = parse_semver(version)
    clauses = [c.strip() for c in range_expr.split(",") if c.strip()]
    return all(_match_single_constraint(ver, clause) for clause in clauses)


def segment_failure_trace(
    raw_trace: str,
    *,
    title: str = "",
    environment: EnvironmentSpec | None = None,
    component: str = "",
    component_version: str = "",
    case_id: str = "",
    tags: list[str] | None = None,
) -> FailureCase:
    """Segment a raw failure trace into a structured Oops Archive FailureCase."""
    env = environment or EnvironmentSpec()
    lines = [ln.strip() for ln in raw_trace.splitlines() if ln.strip()]
    err_matches = _ERROR_CLASS_RE.findall(raw_trace)
    error_class = err_matches[-1] if err_matches else "BuildFailure"

    # Pick the most informative error line as symptom signature
    sig_line = lines[-1] if lines else "Unknown failure"
    for ln in reversed(lines):
        if error_class in ln:
            sig_line = ln
            break
    else:
        for ln in reversed(lines):
            if "error" in ln.lower() or "failed" in ln.lower():
                sig_line = ln
                break

    comp = component
    comp_ver = component_version
    if not comp:
        cv_match = _COMPONENT_VER_RE.search(raw_trace)
        if cv_match:
            comp = cv_match.group(1)
            comp_ver = comp_ver or cv_match.group(2)
        elif env.component_versions:
            comp, comp_ver = next(iter(env.component_versions.items()))
        else:
            comp = "core"
            comp_ver = comp_ver or "0.0.0"
    elif not comp_ver:
        comp_ver = env.component_versions.get(comp, "0.0.0")

    tokens = tokenize(f"{sig_line} {error_class} {comp}")[:16]
    env_keys = sorted(
        [
            f"os:{env.os_name}",
            f"py:{env.python_version}",
            f"schema:{env.schema_version}",
            *[f"flag:{k}={v}" for k, v in env.flags.items()],
        ]
    )
    hyperedge = TriggerHyperedge(
        error_class=error_class,
        component=comp,
        component_version=comp_ver,
        symptom_tokens=tokens,
        env_keys=env_keys,
    )
    cid = case_id or _deterministic_id("GH", f"{sig_line}|{comp}|{comp_ver}|{env.python_version}")
    inferred_title = title or f"{error_class} in {comp} ({comp_ver})"
    return FailureCase(
        case_id=cid,
        title=inferred_title,
        raw_trace=raw_trace,
        symptom_signature=sig_line,
        error_class=error_class,
        environment=env,
        component=comp,
        component_version=comp_ver,
        hyperedge=hyperedge,
        root_cause_status="open",
        attempts=[],
        verified_remedy=None,
        created_at=_now_iso(),
        tags=list(tags or []),
    )


def evaluate_lesson_court(
    case: FailureCase,
    remedy: RemedyAttempt,
    target_env: EnvironmentSpec,
) -> ConstraintVerdict:
    """Symbolic Lesson Court: unify applicability conditions & semver against target_env."""
    app = remedy.applicability
    reasons: list[str] = []
    checks: dict[str, bool] = {}

    py_ok = satisfies_semver_range(target_env.python_version, app.python_range)
    checks["python_version"] = py_ok
    if not py_ok:
        reasons.append(
            f"Python version conflict: target '{target_env.python_version}' does not satisfy '{app.python_range}'."
        )

    schema_ok = satisfies_semver_range(target_env.schema_version, app.schema_range)
    checks["schema_version"] = schema_ok
    if not schema_ok:
        reasons.append(
            f"Schema version conflict: target '{target_env.schema_version}' does not satisfy '{app.schema_range}'."
        )

    target_comp_ver = target_env.component_versions.get(case.component, case.component_version)
    comp_ok = satisfies_semver_range(target_comp_ver, app.component_range)
    checks["component_version"] = comp_ok
    if not comp_ok:
        reasons.append(
            f"Component '{case.component}' version '{target_comp_ver}' does not satisfy '{app.component_range}'."
        )

    os_ok = target_env.os_name.lower() in [o.lower() for o in app.allowed_os]
    checks["os_name"] = os_ok
    if not os_ok:
        reasons.append(
            f"OS '{target_env.os_name}' not in allowed set {app.allowed_os}."
        )

    flags_ok = True
    for k, expected in app.required_flags.items():
        actual = target_env.flags.get(k)
        if actual != expected:
            flags_ok = False
            reasons.append(f"Flag '{k}' is '{actual}', requires '{expected}'.")
    checks["required_flags"] = flags_ok

    accepted = all(checks.values())
    if accepted:
        reasons.append("All symbolic applicability constraints and semver ranges satisfied.")

    return ConstraintVerdict(
        case_id=case.case_id,
        remedy_id=remedy.remedy_id,
        accepted=accepted,
        reasons=reasons,
        checked_constraints=checks,
    )


def adapt_remedy(remedy: RemedyAttempt, target_env: EnvironmentSpec, component: str) -> list[str]:
    """Substitute target environment bindings into an accepted remedy's steps."""
    comp_ver = target_env.component_versions.get(component, "latest")
    bindings = {
        "python_version": target_env.python_version,
        "schema_version": target_env.schema_version,
        "os_name": target_env.os_name,
        "component": component,
        "component_version": comp_ver,
        **remedy.parameters,
    }
    adapted: list[str] = []
    for step in remedy.steps:
        rendered = step
        for key, val in bindings.items():
            rendered = rendered.replace(f"{{{key}}}", str(val))
        adapted.append(rendered)
    return adapted


def match_cases(
    incident: FailureCase,
    archive: list[FailureCase],
    *,
    top_k: int = 5,
) -> list[MatchCandidate]:
    """Retrieve & rank historical cases using weighted similarity + Lesson Court."""
    inc_tokens = set(incident.hyperedge.symptom_tokens) | set(tokenize(incident.raw_trace))
    inc_trigrams = char_trigrams(incident.symptom_signature)
    candidates: list[MatchCandidate] = []

    for hist in archive:
        if hist.case_id == incident.case_id:
            continue
        hist_tokens = set(hist.hyperedge.symptom_tokens) | set(tokenize(hist.raw_trace))
        hist_trigrams = char_trigrams(hist.symptom_signature)

        tok_sim = jaccard_similarity(inc_tokens, hist_tokens)
        tri_sim = jaccard_similarity(inc_trigrams, hist_trigrams)
        lexical_score = 0.6 * tok_sim + 0.4 * tri_sim

        edge_sim = jaccard_similarity(
            incident.hyperedge.symptom_tokens, hist.hyperedge.symptom_tokens
        )
        structural_score = edge_sim

        comp_match = 1.0 if hist.component == incident.component else 0.0
        err_match = 1.0 if hist.error_class == incident.error_class else 0.0
        component_score = 0.5 * comp_match + 0.5 * err_match

        total_score = 0.45 * lexical_score + 0.35 * structural_score + 0.20 * component_score

        remedy = hist.verified_remedy or (hist.attempts[0] if hist.attempts else None)
        if remedy is None:
            verdict = ConstraintVerdict(
                case_id=hist.case_id,
                remedy_id="NONE",
                accepted=False,
                reasons=["Historical case has no recorded remedy."],
                checked_constraints={},
            )
            adapted: list[str] = []
        else:
            verdict = evaluate_lesson_court(hist, remedy, incident.environment)
            adapted = (
                adapt_remedy(remedy, incident.environment, incident.component)
                if verdict.accepted
                else []
            )

        candidates.append(
            MatchCandidate(
                case=hist,
                total_score=total_score,
                lexical_score=lexical_score,
                structural_score=structural_score,
                component_score=component_score,
                verdict=verdict,
                adapted_steps=adapted,
            )
        )

    candidates.sort(
        key=lambda c: (1 if c.verdict.accepted else 0, round(c.total_score, 6)),
        reverse=True,
    )
    return candidates[:top_k]


def verify_remedy(
    case: FailureCase,
    remedy: RemedyAttempt,
    *,
    pre_exit_code: int,
    post_exit_code: int,
    pre_signature: str,
    post_signature: str,
) -> VerificationReceipt:
    """Confirm pre/post execution state transition before promoting a remedy."""
    passed = (
        pre_exit_code != 0
        and post_exit_code == 0
        and bool(pre_signature.strip())
        and pre_signature.strip() != post_signature.strip()
    )
    verified_at = _now_iso()
    payload = {
        "case_id": case.case_id,
        "remedy_id": remedy.remedy_id,
        "pre_exit_code": pre_exit_code,
        "post_exit_code": post_exit_code,
        "pre_signature": pre_signature,
        "post_signature": post_signature,
        "passed": passed,
    }
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    receipt_id = _deterministic_id("RCPT", f"{case.case_id}|{remedy.remedy_id}|{digest}")
    if passed:
        remedy.verified = True
        remedy.outcome = "resolved"
        case.verified_remedy = remedy
        case.root_cause_status = "resolved"
    return VerificationReceipt(
        receipt_id=receipt_id,
        case_id=case.case_id,
        remedy_id=remedy.remedy_id,
        pre_exit_code=pre_exit_code,
        post_exit_code=post_exit_code,
        pre_signature=pre_signature,
        post_signature=post_signature,
        passed=passed,
        digest=digest,
        verified_at=verified_at,
    )


def _rule_matches_case(rule: PreventionRule, case: FailureCase) -> bool:
    case_tokens = set(tokenize(case.raw_trace)) | set(case.hyperedge.symptom_tokens)
    overlap = jaccard_similarity(rule.pattern_tokens, case_tokens)
    same_err = rule.error_class == case.error_class
    env_ok = satisfies_semver_range(
        case.environment.python_version, rule.applicability.python_range
    ) and satisfies_semver_range(
        case.environment.schema_version, rule.applicability.schema_range
    )
    return env_ok and ((same_err and overlap >= 0.20) or overlap >= 0.40)


def backtest_rule(
    rule: PreventionRule,
    positive_cases: list[FailureCase],
    negative_cases: list[FailureCase],
    *,
    min_precision: float = 0.80,
    max_fpr: float = 0.10,
) -> BacktestReport:
    """Backtest a candidate PreventionRule against historical positive & negative cases."""
    tp = sum(1 for c in positive_cases if _rule_matches_case(rule, c))
    fn = len(positive_cases) - tp
    fp = sum(1 for c in negative_cases if _rule_matches_case(rule, c))
    tn = len(negative_cases) - fp

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    gate_passed = (tp > 0) and (precision >= min_precision) and (fpr <= max_fpr)
    if gate_passed:
        gate_reason = (
            f"Precision {precision:.2f} >= {min_precision:.2f} and FPR {fpr:.2f} <= {max_fpr:.2f}."
        )
    else:
        gate_reason = (
            f"Blocked by backtest gate: precision={precision:.2f} (need >= {min_precision:.2f}), "
            f"FPR={fpr:.2f} (need <= {max_fpr:.2f})."
        )

    report = BacktestReport(
        rule_id=rule.rule_id,
        true_positives=tp,
        false_negatives=fn,
        false_positives=fp,
        true_negatives=tn,
        precision=round(precision, 4),
        recall=round(recall, 4),
        false_positive_rate=round(fpr, 4),
        gate_passed=gate_passed,
        gate_reason=gate_reason,
    )
    rule.backtest = report
    rule.status = "active" if gate_passed else "draft"
    return report


def synthesize_prevention_rule(
    case: FailureCase,
    remedy: RemedyAttempt,
    positive_cases: list[FailureCase],
    negative_cases: list[FailureCase],
    *,
    rule_id: str = "",
) -> PreventionRule:
    """Compile an advisory PreventionRule from a verified case and backtest it."""
    if not remedy.verified:
        raise ValueError(
            f"Cannot synthesize PreventionRule from unverified remedy '{remedy.remedy_id}'."
        )
    rid = rule_id or _deterministic_id("RULE", f"{case.case_id}|{remedy.remedy_id}")
    tokens = case.hyperedge.symptom_tokens[:8]
    rule = PreventionRule(
        rule_id=rid,
        source_case_id=case.case_id,
        title=f"Pre-flight guard: {remedy.title}",
        pattern_tokens=tokens,
        error_class=case.error_class,
        applicability=remedy.applicability,
        advice=" -> ".join(remedy.steps),
        status="draft",
    )
    backtest_rule(rule, positive_cases, negative_cases)
    return rule


def replay_and_track_relapse(
    rule: PreventionRule,
    case: FailureCase,
    *,
    recurred: bool,
    false_alarm: bool = False,
    auto_retire_threshold: float = 0.35,
) -> RelapseRecord:
    """Update relapse & staleness metrics for a PreventionRule and auto-retire if stale."""
    rule.total_checks += 1
    if recurred:
        rule.recurrence_count += 1
    relapse_rate = rule.recurrence_count / max(1, rule.total_checks)
    if false_alarm:
        rule.staleness_score = min(1.0, round(rule.staleness_score + 0.30, 4))
    elif recurred:
        rule.staleness_score = min(1.0, round(rule.staleness_score + 0.25, 4))
    else:
        rule.staleness_score = max(0.0, round(rule.staleness_score * 0.90, 4))

    action = "keep_active"
    if rule.status == "active" and (
        relapse_rate > auto_retire_threshold or rule.staleness_score >= 0.80
    ):
        rule.status = "retired"
        rule.retired_reason = (
            f"Auto-retired by Relapse Tracker (relapse_rate={relapse_rate:.2f}, "
            f"staleness={rule.staleness_score:.2f})."
        )
        action = "auto_retired"

    return RelapseRecord(
        rule_id=rule.rule_id,
        case_id=case.case_id,
        recurred=recurred,
        false_alarm=false_alarm,
        relapse_rate=round(relapse_rate, 4),
        staleness_score=rule.staleness_score,
        action_taken=action,
        recorded_at=_now_iso(),
    )


def retire_rule(rule: PreventionRule, reason: str = "Manually retired by operator.") -> PreventionRule:
    """Explicitly retire a PreventionRule."""
    rule.status = "retired"
    rule.retired_reason = reason
    return rule


def build_demo_archive() -> tuple[list[FailureCase], list[FailureCase], list[FailureCase]]:
    """Build deterministic historical archive + positive/negative backtest fixtures."""
    env_legacy = EnvironmentSpec(
        os_name="linux",
        python_version="3.10.14",
        schema_version="1.4.0",
        component_versions={"pydantic": "1.10.15", "config-loader": "1.2.0"},
    )
    remedy_legacy = RemedyAttempt(
        remedy_id="REM-001",
        title="Pin pydantic<2.0 and use v1 BaseSettings",
        steps=[
            "pip install 'pydantic<2.0' on Python {python_version}",
            "Keep `from pydantic import BaseSettings` for schema {schema_version}",
        ],
        applicability=ApplicabilityCondition(
            python_range=">=3.8,<3.12",
            schema_range="^1.0.0",
            component_range=">=1.0.0,<2.0.0",
        ),
        verified=True,
        outcome="resolved",
    )
    case_1 = segment_failure_trace(
        "ImportError: cannot import name 'BaseSettings' from 'pydantic' in config_loader.py\n"
        "pydantic==1.10.15 BaseSettings migration check failed",
        title="Legacy BaseSettings import drift (Python 3.10 / schema v1)",
        environment=env_legacy,
        component="pydantic",
        component_version="1.10.15",
        case_id="GH-001",
        tags=["pydantic", "legacy", "v1"],
    )
    case_1.attempts = [remedy_legacy]
    case_1.verified_remedy = remedy_legacy
    case_1.root_cause_status = "resolved"

    env_v2 = EnvironmentSpec(
        os_name="linux",
        python_version="3.12.2",
        schema_version="2.0.0",
        component_versions={"pydantic": "2.6.1", "pydantic-settings": "2.2.1"},
    )
    remedy_v2 = RemedyAttempt(
        remedy_id="REM-002",
        title="Install pydantic-settings>=2.1 and migrate BaseSettings import",
        steps=[
            "Install `pydantic-settings>=2.1.0` in Python {python_version}",
            "Update import to `from pydantic_settings import BaseSettings` for schema {schema_version}",
            "Run `pytest tests/test_config_schema.py` to confirm clean load",
        ],
        applicability=ApplicabilityCondition(
            python_range=">=3.11",
            schema_range="^2.0.0",
            component_range=">=2.0.0",
        ),
        verified=True,
        outcome="resolved",
    )
    case_2 = segment_failure_trace(
        "PydanticImportError: `BaseSettings` has been moved to the `pydantic-settings` package.\n"
        "pydantic==2.6.1 BaseSettings import error in settings.py",
        title="Pydantic v2 BaseSettings package split (Python 3.12 / schema v2)",
        environment=env_v2,
        component="pydantic",
        component_version="2.6.1",
        case_id="GH-002",
        tags=["pydantic", "v2", "migration"],
    )
    case_2.attempts = [remedy_v2]
    case_2.verified_remedy = remedy_v2
    case_2.root_cause_status = "resolved"

    positives = [
        case_2,
        segment_failure_trace(
            "PydanticImportError: BaseSettings moved to pydantic-settings package on pydantic==2.7.0",
            title="CI build BaseSettings split",
            environment=env_v2,
            component="pydantic",
            component_version="2.7.0",
            case_id="POS-001",
        ),
        segment_failure_trace(
            "PydanticImportError: `BaseSettings` has been moved to `pydantic-settings` in worker.py",
            title="Worker BaseSettings import error",
            environment=env_v2,
            component="pydantic",
            component_version="2.6.4",
            case_id="POS-002",
        ),
    ]
    negatives = [
        segment_failure_trace(
            "ZeroDivisionError: division by zero in metrics_aggregator.py",
            title="Unrelated math bug",
            environment=env_v2,
            component="metrics",
            component_version="1.0.0",
            case_id="NEG-001",
        ),
        segment_failure_trace(
            "TimeoutError: Redis healthcheck timed out after 5000ms",
            title="Redis transient timeout",
            environment=env_v2,
            component="redis",
            component_version="7.2.0",
            case_id="NEG-002",
        ),
        segment_failure_trace(
            "FileNotFoundError: missing fixtures/sample.csv",
            title="Missing test fixture",
            environment=env_v2,
            component="io",
            component_version="1.0.0",
            case_id="NEG-003",
        ),
        case_1,  # Legacy Python 3.10 / schema v1 must NOT trigger v2 rule
    ]
    return [case_1, case_2], positives, negatives


def run_demo() -> CaseLearningDossier:
    """Execute the deterministic end-to-end 4R Case-Learning Dossier fixture."""
    archive, positives, negatives = build_demo_archive()
    current_env = EnvironmentSpec(
        os_name="linux",
        python_version="3.12.4",
        schema_version="2.1.0",
        component_versions={"pydantic": "2.7.1", "config-loader": "2.1.0"},
    )
    incident = segment_failure_trace(
        "Traceback (most recent call last):\n"
        "  File 'app/settings.py', line 4, in <module>\n"
        "    from pydantic import BaseSettings\n"
        "PydanticImportError: `BaseSettings` has been moved to the `pydantic-settings` package.\n"
        "Build failed with pydantic==2.7.1",
        title="Build failure: BaseSettings import broken on Python 3.12.4 / schema 2.1.0",
        environment=current_env,
        component="pydantic",
        component_version="2.7.1",
        case_id="GH-NEW-001",
        tags=["demo", "build-failure"],
    )

    matches = match_cases(incident, archive, top_k=5)
    winning = next((m for m in matches if m.verdict.accepted), None)
    receipt: VerificationReceipt | None = None
    rule: PreventionRule | None = None
    relapses: list[RelapseRecord] = []

    if winning is not None and winning.case.verified_remedy is not None:
        adapted_remedy = RemedyAttempt(
            remedy_id=f"{winning.case.verified_remedy.remedy_id}-ADAPTED",
            title=winning.case.verified_remedy.title,
            steps=winning.adapted_steps,
            applicability=winning.case.verified_remedy.applicability,
            verified=False,
            outcome="pending",
        )
        receipt = verify_remedy(
            incident,
            adapted_remedy,
            pre_exit_code=1,
            post_exit_code=0,
            pre_signature="PydanticImportError: BaseSettings moved to pydantic-settings",
            post_signature="OK: 18 passed in 0.42s",
        )
        rule = synthesize_prevention_rule(
            incident,
            adapted_remedy,
            positive_cases=[incident, *positives],
            negative_cases=negatives,
            rule_id="RULE-001",
        )
        relapses.append(
            replay_and_track_relapse(rule, incident, recurred=False, false_alarm=False)
        )

    return CaseLearningDossier(
        incident_title=incident.title,
        incident_case=incident,
        matches=matches,
        winning_candidate=winning,
        verification_receipt=receipt,
        synthesized_rule=rule,
        relapse_records=relapses,
        summary_note=(
            "Lesson Court rejected GH-001 (Python <3.12 / schema v1 conflict), "
            "accepted & adapted GH-002, verified clean build, and activated RULE-001."
        ),
    )
