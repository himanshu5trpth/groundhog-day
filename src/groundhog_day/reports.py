"""Terminal, JSON, JSON-LD, Markdown, and Dark-Mode HTML 4R Case-Learning Dossier."""

from __future__ import annotations

import html
import json
from typing import Any

from .models import CaseLearningDossier
from .storage import JSONLD_CONTEXT


def _c(text: str, code: str, use_color: bool) -> str:
    if not use_color:
        return text
    return f"\033[{code}m{text}\033[0m"


def format_dossier_text(dossier: CaseLearningDossier, *, no_color: bool = False) -> str:
    use_color = not no_color
    lines: list[str] = []
    lines.append(_c("=== GROUNDHOG DAY :: 4R CASE-LEARNING DOSSIER ===", "1;36", use_color))
    lines.append(
        _c("Status: ", "1", use_color)
        + f"{dossier.incident_case.case_id} | {dossier.incident_title}"
    )
    lines.append(
        f"Environment: Python {dossier.incident_case.environment.python_version} | "
        f"Schema {dossier.incident_case.environment.schema_version} | "
        f"OS {dossier.incident_case.environment.os_name}"
    )
    lines.append(f"Signature: {dossier.incident_case.symptom_signature}")
    lines.append("")

    lines.append(_c("[1/4] SEEN THIS BEFORE + LESSON COURT", "1;33", use_color))
    for cand in dossier.matches:
        status_tag = (
            _c("ACCEPTED", "1;32", use_color)
            if cand.verdict.accepted
            else _c("REJECTED", "1;31", use_color)
        )
        lines.append(
            f"  - {cand.case.case_id} ({cand.case.title}) | score={cand.total_score:.3f} "
            f"[lex={cand.lexical_score:.2f}, struct={cand.structural_score:.2f}, comp={cand.component_score:.2f}] -> {status_tag}"
        )
        for reason in cand.verdict.reasons:
            lines.append(f"      reason: {reason}")
        if cand.adapted_steps:
            for idx, step in enumerate(cand.adapted_steps, start=1):
                lines.append(f"      step {idx}: {step}")
    lines.append("")

    lines.append(_c("[2/4] NEVER AGAIN :: VERIFICATION RECEIPT", "1;32", use_color))
    if dossier.verification_receipt:
        rc = dossier.verification_receipt
        verdict = _c("PASSED", "1;32", use_color) if rc.passed else _c("FAILED", "1;31", use_color)
        lines.append(
            f"  Receipt {rc.receipt_id} [{verdict}] | exit {rc.pre_exit_code} -> {rc.post_exit_code}"
        )
        lines.append(f"  Pre : {rc.pre_signature}")
        lines.append(f"  Post: {rc.post_signature}")
        lines.append(f"  SHA-256: {rc.digest[:24]}...")
    else:
        lines.append("  No verification receipt recorded.")
    lines.append("")

    lines.append(_c("[3/4] NEVER AGAIN :: PREVENTION RULE & BACKTEST", "1;35", use_color))
    if dossier.synthesized_rule:
        rule = dossier.synthesized_rule
        lines.append(f"  Rule {rule.rule_id} [{rule.status.upper()}]: {rule.title}")
        if rule.backtest:
            bt = rule.backtest
            lines.append(
                f"  Backtest: TP={bt.true_positives} FP={bt.false_positives} "
                f"FN={bt.false_negatives} TN={bt.true_negatives} | "
                f"precision={bt.precision:.2f} recall={bt.recall:.2f} FPR={bt.false_positive_rate:.2f}"
            )
            lines.append(f"  Gate: {bt.gate_reason}")
    else:
        lines.append("  No prevention rule synthesized.")
    lines.append("")

    lines.append(_c("[4/4] RELAPSE TRACKER", "1;34", use_color))
    if dossier.relapse_records:
        for rel in dossier.relapse_records:
            lines.append(
                f"  Rule {rel.rule_id} | recurred={rel.recurred} | "
                f"relapse_rate={rel.relapse_rate:.2f} | staleness={rel.staleness_score:.2f} | action={rel.action_taken}"
            )
    else:
        lines.append("  No relapse observations yet.")

    if dossier.summary_note:
        lines.append("")
        lines.append(_c("Verdict: ", "1;36", use_color) + dossier.summary_note)
    return "\n".join(lines)


def format_dossier_markdown(dossier: CaseLearningDossier) -> str:
    lines: list[str] = [
        f"# 4R Case-Learning Dossier: {dossier.incident_case.case_id}",
        "",
        f"**Incident:** {dossier.incident_title}  ",
        f"**Environment:** Python `{dossier.incident_case.environment.python_version}`, Schema `{dossier.incident_case.environment.schema_version}`, OS `{dossier.incident_case.environment.os_name}`  ",
        f"**Symptom:** `{dossier.incident_case.symptom_signature}`",
        "",
        "## Lesson Court & Case Matches",
        "",
        "| Case | Score | Verdict | Reason |",
        "| --- | ---: | --- | --- |",
    ]
    for m in dossier.matches:
        verdict = "ACCEPTED" if m.verdict.accepted else "REJECTED"
        reason = "; ".join(m.verdict.reasons)
        lines.append(f"| `{m.case.case_id}` | {m.total_score:.3f} | **{verdict}** | {reason} |")

    if dossier.verification_receipt:
        rc = dossier.verification_receipt
        lines.extend(
            [
                "",
                "## Verification Receipt",
                "",
                f"- **Receipt ID:** `{rc.receipt_id}`",
                f"- **Passed:** `{rc.passed}` (`exit {rc.pre_exit_code} -> {rc.post_exit_code}`)",
                f"- **Digest:** `{rc.digest}`",
            ]
        )

    if dossier.synthesized_rule:
        r = dossier.synthesized_rule
        lines.extend(
            [
                "",
                "## Synthesized PreventionRule",
                "",
                f"- **Rule:** `{r.rule_id}` (`{r.status}`)",
                f"- **Advice:** {r.advice}",
            ]
        )
        if r.backtest:
            bt = r.backtest
            lines.append(
                f"- **Backtest:** TP={bt.true_positives}, FP={bt.false_positives}, "
                f"Precision={bt.precision:.2f}, FPR={bt.false_positive_rate:.2f} ({bt.gate_reason})"
            )

    if dossier.summary_note:
        lines.extend(["", f"> {dossier.summary_note}"])
    return "\n".join(lines)


def format_dossier_jsonld(dossier: CaseLearningDossier) -> str:
    payload: dict[str, Any] = {
        "@context": JSONLD_CONTEXT,
        "id": f"urn:groundhog:dossier:{dossier.incident_case.case_id}",
        "type": "CaseLearningDossier",
        **dossier.to_dict(),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def format_dossier_html(dossier: CaseLearningDossier) -> str:
    """Render a self-contained dark-mode interactive 4R Case-Learning Dossier."""
    esc = html.escape
    inc = dossier.incident_case
    rc = dossier.verification_receipt
    rule = dossier.synthesized_rule

    match_rows = []
    for m in dossier.matches:
        badge_cls = "badge-pass" if m.verdict.accepted else "badge-fail"
        badge_txt = "ACCEPTED" if m.verdict.accepted else "REJECTED"
        reasons_html = "".join(f"<li>{esc(r)}</li>" for r in m.verdict.reasons)
        steps_html = (
            "<ol>" + "".join(f"<li><code>{esc(s)}</code></li>" for s in m.adapted_steps) + "</ol>"
            if m.adapted_steps
            else "<span class='muted'>No steps adapted (rejected by Lesson Court).</span>"
        )
        match_rows.append(
            f"""
            <div class="card match-card" data-status="{badge_txt.lower()}">
              <div class="card-head">
                <div>
                  <span class="mono id-pill">{esc(m.case.case_id)}</span>
                  <strong>{esc(m.case.title)}</strong>
                </div>
                <span class="badge {badge_cls}">{badge_txt}</span>
              </div>
              <div class="metrics-row">
                <span>Total: <strong>{m.total_score:.3f}</strong></span>
                <span>Lexical: {m.lexical_score:.2f}</span>
                <span>Structural: {m.structural_score:.2f}</span>
                <span>Component: {m.component_score:.2f}</span>
              </div>
              <ul class="reasons">{reasons_html}</ul>
              <div class="steps-box">{steps_html}</div>
            </div>
            """
        )

    receipt_html = (
        f"""
        <div class="card">
          <div class="card-head">
            <span class="mono id-pill">{esc(rc.receipt_id)}</span>
            <span class="badge {'badge-pass' if rc.passed else 'badge-fail'}">{'VERIFIED' if rc.passed else 'FAILED'}</span>
          </div>
          <p><strong>Exit Transition:</strong> <code>{rc.pre_exit_code}</code> &rarr; <code>{rc.post_exit_code}</code></p>
          <p><strong>Pre-fix:</strong> <code>{esc(rc.pre_signature)}</code></p>
          <p><strong>Post-fix:</strong> <code>{esc(rc.post_signature)}</code></p>
          <p class="mono muted">SHA-256: {esc(rc.digest)}</p>
        </div>
        """
        if rc
        else "<div class='card muted'>No verification receipt available.</div>"
    )

    if rule and rule.backtest:
        bt = rule.backtest
        rule_html = f"""
        <div class="card">
          <div class="card-head">
            <div><span class="mono id-pill">{esc(rule.rule_id)}</span> <strong>{esc(rule.title)}</strong></div>
            <span class="badge badge-pass">{esc(rule.status.upper())}</span>
          </div>
          <p><strong>Advisory Guard:</strong> <code>{esc(rule.advice)}</code></p>
          <div class="grid-4">
            <div class="stat"><div class="stat-val">{bt.true_positives}</div><div class="stat-lbl">True Positives</div></div>
            <div class="stat"><div class="stat-val">{bt.false_positives}</div><div class="stat-lbl">False Positives</div></div>
            <div class="stat"><div class="stat-val">{bt.precision:.0%}</div><div class="stat-lbl">Precision</div></div>
            <div class="stat"><div class="stat-val">{bt.false_positive_rate:.0%}</div><div class="stat-lbl">False Alarm Rate</div></div>
          </div>
          <p class="muted">{esc(bt.gate_reason)}</p>
        </div>
        """
    else:
        rule_html = "<div class='card muted'>No prevention rule compiled.</div>"

    relapse_rows = "".join(
        f"<tr><td class='mono'>{esc(rl.rule_id)}</td><td>{esc(rl.case_id)}</td>"
        f"<td>{rl.recurred}</td><td>{rl.relapse_rate:.2f}</td>"
        f"<td>{rl.staleness_score:.2f}</td><td><span class='badge badge-pass'>{esc(rl.action_taken)}</span></td></tr>"
        for rl in dossier.relapse_records
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Groundhog Day — 4R Case-Learning Dossier ({esc(inc.case_id)})</title>
<style>
  :root {{
    --bg: #0f1419; --panel: #161d24; --border: #27323f;
    --text: #e7eef5; --muted: #8fa1b3; --teal: #2dd4bf;
    --amber: #f59e0b; --green: #22c55e; --red: #ef4444;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: var(--bg); color: var(--text); line-height: 1.5; }}
  .wrap {{ max-width: 1040px; margin: 0 auto; padding: 28px 20px 60px; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; border-bottom: 1px solid var(--border); padding-bottom: 18px; margin-bottom: 22px; }}
  h1 {{ margin: 0 0 6px; font-size: 1.55rem; color: var(--teal); }}
  .subtitle {{ color: var(--muted); font-size: 0.95rem; margin: 0; }}
  .tabs {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 18px; }}
  .tab-btn {{ background: var(--panel); color: var(--text); border: 1px solid var(--border); padding: 8px 14px; border-radius: 8px; cursor: pointer; font-weight: 600; }}
  .tab-btn.active {{ border-color: var(--teal); color: var(--teal); }}
  .panel {{ display: none; }}
  .panel.active {{ display: block; }}
  .card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; margin-bottom: 14px; }}
  .card-head {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 10px; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.88rem; }}
  .id-pill {{ background: #1f2b37; color: var(--teal); padding: 2px 8px; border-radius: 6px; margin-right: 8px; }}
  .badge {{ padding: 3px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 700; letter-spacing: 0.03em; }}
  .badge-pass {{ background: rgba(34,197,94,0.16); color: #4ade80; border: 1px solid rgba(34,197,94,0.35); }}
  .badge-fail {{ background: rgba(239,68,68,0.16); color: #f87171; border: 1px solid rgba(239,68,68,0.35); }}
  .metrics-row {{ display: flex; gap: 18px; flex-wrap: wrap; color: var(--muted); font-size: 0.9rem; margin-bottom: 8px; }}
  .grid-4 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 14px 0; }}
  .stat {{ background: #11171d; border: 1px solid var(--border); border-radius: 10px; padding: 12px; text-align: center; }}
  .stat-val {{ font-size: 1.4rem; font-weight: 700; color: var(--teal); }}
  .stat-lbl {{ font-size: 0.8rem; color: var(--muted); }}
  .muted {{ color: var(--muted); }}
  pre {{ background: #0b0f13; border: 1px solid var(--border); border-radius: 8px; padding: 12px; overflow-x: auto; font-size: 0.85rem; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--border); }}
  .filter-bar {{ display: flex; gap: 8px; margin-bottom: 12px; }}
  .filter-btn {{ background: transparent; color: var(--muted); border: 1px solid var(--border); padding: 4px 10px; border-radius: 6px; cursor: pointer; }}
  .filter-btn.active {{ color: var(--teal); border-color: var(--teal); }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Groundhog Day — 4R Case-Learning Dossier</h1>
      <p class="subtitle">{esc(dossier.incident_title)}</p>
    </div>
    <span class="badge badge-pass">{esc(inc.root_cause_status.upper())}</span>
  </header>

  <div class="card">
    <div class="metrics-row">
      <span>Case: <strong class="mono">{esc(inc.case_id)}</strong></span>
      <span>Python: <strong>{esc(inc.environment.python_version)}</strong></span>
      <span>Schema: <strong>{esc(inc.environment.schema_version)}</strong></span>
      <span>Component: <strong>{esc(inc.component)} {esc(inc.component_version)}</strong></span>
    </div>
    <pre>{esc(inc.raw_trace)}</pre>
    <p class="muted">{esc(dossier.summary_note)}</p>
  </div>

  <div class="tabs">
    <button class="tab-btn active" onclick="showTab('court', this)">1. Lesson Court ({len(dossier.matches)})</button>
    <button class="tab-btn" onclick="showTab('verify', this)">2. Verification Receipt</button>
    <button class="tab-btn" onclick="showTab('rule', this)">3. PreventionRule &amp; Backtest</button>
    <button class="tab-btn" onclick="showTab('relapse', this)">4. Relapse Tracker</button>
  </div>

  <section id="tab-court" class="panel active">
    <div class="filter-bar">
      <button class="filter-btn active" onclick="filterMatches('all', this)">All</button>
      <button class="filter-btn" onclick="filterMatches('accepted', this)">Accepted</button>
      <button class="filter-btn" onclick="filterMatches('rejected', this)">Rejected</button>
    </div>
    {''.join(match_rows)}
  </section>

  <section id="tab-verify" class="panel">{receipt_html}</section>
  <section id="tab-rule" class="panel">{rule_html}</section>
  <section id="tab-relapse" class="panel">
    <div class="card">
      <table>
        <thead><tr><th>Rule</th><th>Case</th><th>Recurred</th><th>Relapse Rate</th><th>Staleness</th><th>Action</th></tr></thead>
        <tbody>{relapse_rows}</tbody>
      </table>
    </div>
  </section>
</div>
<script>
function showTab(id, btn) {{
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + id).classList.add('active');
  btn.classList.add('active');
}}
function filterMatches(status, btn) {{
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('.match-card').forEach(c => {{
    c.style.display = (status === 'all' || c.dataset.status === status) ? 'block' : 'none';
  }});
}}
</script>
</body>
</html>
"""


def render_dossier(
    dossier: CaseLearningDossier,
    fmt: str = "text",
    *,
    no_color: bool = False,
) -> str:
    fmt_l = fmt.lower()
    if fmt_l == "json":
        return json.dumps(dossier.to_dict(), indent=2, ensure_ascii=False)
    if fmt_l == "jsonld":
        return format_dossier_jsonld(dossier)
    if fmt_l == "markdown":
        return format_dossier_markdown(dossier)
    if fmt_l == "html":
        return format_dossier_html(dossier)
    return format_dossier_text(dossier, no_color=no_color)
