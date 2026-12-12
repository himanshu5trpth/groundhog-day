<p align="center">
  <img src="assets/logo.png" alt="Groundhog Day mascot" width="220">
</p>

<h1 align="center">Groundhog Day</h1>

<p align="center"><em>Make new mistakes, not the same old ones.</em></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="MIT License"></a>
  <a href="https://github.com/himanshu5trpth/groundhog-day/releases"><img src="https://img.shields.io/badge/Version-1.0.0-teal.svg" alt="Version 1.0.0"></a>
  <img src="https://img.shields.io/badge/Platforms-Claude%20%7C%20Antigravity%20%7C%20Codex%20%7C%20CLI-2dd4bf.svg" alt="Supported Platforms">
  <a href="https://github.com/himanshu5trpth/groundhog-day/actions/workflows/ci.yml"><img src="https://github.com/himanshu5trpth/groundhog-day/actions/workflows/ci.yml/badge.svg" alt="CI Status"></a>
</p>

Groundhog Day is a neurosymbolic 4R case-based incident learning engine and agent skill. It turns raw stack traces and build failures into structured cases, checks candidate fixes through a symbolic **Lesson Court** before suggesting them, demands pre/post execution proof via **VerificationReceipts**, and compiles backtested **PreventionRules** with automatic relapse retirement.

## Why it matters and who benefits

Debugging loops waste hours when teams or coding agents repeatedly try fixes that only worked on an older Python, schema, or library major version. Groundhog Day stops that loop without hiding behind opaque heuristics:

- **Developers and SREs** get deterministic incident retrieval, explicit version-conflict rejections before running stale commands, and pre-flight advisory rules.
- **Researchers and students** get a zero-dependency, inspectable 4R Case-Based Reasoning (Retrieve, Reuse, Revise, Retain) reference implementation with SQLite WAL persistence and canonical JSON-LD export.
- **AI coding agents (Claude Code, Antigravity, ChatGPT / Codex)** get a stdio MCP 2026 server and `/groundhog` skill that remembers verified fixes across sessions.

## How it works

<p align="center">
  <img src="assets/overview.png" alt="Groundhog Day 4R Overview Diagram" width="100%">
</p>

## See it run

<p align="center">
  <img src="assets/demo.gif" alt="Groundhog Day CLI and 4R HTML Dossier Demo" width="100%">
</p>

Read the full captured CLI output in [assets/demo-transcript.txt](assets/demo-transcript.txt).

## Platform packages

| Host | Entry / Discovery | Slash or Tool Trigger | Transport |
| --- | --- | --- | --- |
| Claude Code | `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `skills/groundhog/` | `/groundhog` | MCP stdio + Skill |
| Antigravity | `plugin.json`, `.agents/plugins/marketplace.json`, `skills/groundhog/` | `/groundhog` | MCP stdio + Skill |
| ChatGPT / Codex | `plugin.json`, `skills/groundhog-day/` | `$groundhog` | MCP stdio |
| Local CLI / Python | `groundhog` / `groundhog.cmd` / `pyproject.toml` | `groundhog` | Direct CLI |

## Install

### Claude Code

```bash
claude plugin marketplace add himanshu5trpth/groundhog-day
claude plugin install groundhog-day
```

### Antigravity

```bash
antigravity plugin install https://github.com/himanshu5trpth/groundhog-day
```

### ChatGPT / Codex

```bash
codex mcp add groundhog -- groundhog mcp
```

### Local pip or direct ZIP

```bash
git clone https://github.com/himanshu5trpth/groundhog-day.git
cd groundhog-day
pip install -e .
```

Or download the repository ZIP from GitHub, extract it, and run `./groundhog doctor` (Linux/macOS) or `groundhog.cmd doctor` (Windows).

## Quick start

```bash
# Check environment and 4R subsystems
groundhog --no-color doctor

# Run the built-in 4R Case-Learning Dossier fixture
groundhog demo

# Generate the dark-mode interactive HTML 4R Case-Learning Dossier
groundhog --format html --output dossier.html demo

# Match a new failure trace against the Oops Archive
groundhog --format json match "PydanticImportError: BaseSettings moved to pydantic-settings"
```

## Detailed workflow

Import a JUnit XML report from `pytest --junitxml=results.xml`, or a JSON report from
the [pytest-json-report plugin](https://github.com/numirias/pytest-json-report).

```bash
groundhog --dry-run --format json import-report results.xml
groundhog --config archive.json import-report results.xml
```

Set `db_path` in `archive.json` to keep the imported cases between runs. The importer
records failed tests and test errors, preserves the archive's existing cases when a
report is reimported, and copies the Python version and OS when the report provides them.

<p align="center">
  <img src="assets/architecture.png" alt="Groundhog Day Full Component Architecture" width="100%">
</p>

1. **Oops Archive (`record`)**: Segments raw failure traces into structured `FailureCase` records containing `Symptom`, `EnvironmentSpec`, `ComponentVersion`, and a `TriggerHyperedge`.
2. **Seen This Before & Lesson Court (`match`, `remedy`)**: Ranks historical cases by weighted lexical (Jaccard + character trigrams), structural hyperedge, and component/error-class similarity. **Lesson Court** then evaluates `ApplicabilityCondition` predicates and SemVer ranges (`>=`, `<`, `^`, `~`) without `eval()`, rejecting incompatible major versions explicitly before adapting parameters.
3. **Never Again (`verify`, `lesson`)**: Remedies are promoted only after a `VerificationReceipt` confirms a non-zero-to-zero exit transition and changed signature. `lesson` compiles an advisory `PreventionRule` and backtests it against historical positive and negative cases, enforcing `precision >= 0.80` and `false_positive_rate <= 0.10` before activation.
4. **Relapse Tracker (`replay`, `retire`)**: Tracks recurrence and false-alarm rates over time and auto-retires stale or noisy rules.

## Commands and options

### Global options

- `--help`, `-h`: Show help message and exit.
- `--version`: Print `groundhog-day` version.
- `--config <path>`: Load JSON configuration (such as `db_path`).
- `--output <path>`, `-o`: Write output to a workspace-contained file.
- `--format {text,json,jsonld,markdown,html}`, `-f`: Choose output format.
- `--verbose`, `-v`: Enable verbose diagnostics.
- `--quiet`, `-q`: Suppress banner chatter.
- `--dry-run`: Preview mutations without writing to disk or SQLite.
- `--no-color`: Disable ANSI terminal colors.

### Subcommands

- `doctor`: Verify Python stdlib engine, SQLite WAL, and MCP readiness.
- `demo`: Run the end-to-end 4R fixture (rejects `GH-001`, adapts `GH-002`, verifies receipt, activates `RULE-001`).
- `inspect`: Inspect stored cases and rules.
- `record <trace>`: Segment and record a failure trace into the Oops Archive.
- `match <trace>`: Retrieve analogous historical cases and Lesson Court verdicts.
- `remedy <trace>`: Evaluate applicability and print adapted repair steps.
- `verify`: Record a pre/post `VerificationReceipt`.
- `lesson <trace>`: Synthesize and backtest an advisory `PreventionRule`.
- `replay`: Record a relapse or clean-pass observation in Relapse Tracker.
- `retire <rule_id>`: Retire a stale or superseded `PreventionRule`.
- `export`: Export the full archive as canonical JSON-LD.
- `mcp`: Start the stdio MCP 2026 JSON-RPC 2.0 server.
- `install-host {claude,antigravity,codex}`: Print host integration commands.

## Testing

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## License

MIT License. Copyright (c) 2026 Himanshu Tripathi. See [LICENSE](LICENSE).
