# Worked Input / Output Examples

## Example 1: Lesson Court Rejects Incompatible Major Version

**Input**:
- Trace: `PydanticImportError: BaseSettings has been moved to pydantic-settings`
- Target Environment: `python_version=3.12.4`, `schema_version=2.1.0`

**Output Summary**:
- `GH-001` (`pydantic<2.0` on Python 3.10 / schema v1): **REJECTED** by Lesson Court (`Python version conflict: target '3.12.4' does not satisfy '>=3.8,<3.12'`; `Schema version conflict: target '2.1.0' does not satisfy '^1.0.0'`).
- `GH-002` (`pydantic-settings>=2.1` on Python 3.12 / schema v2): **ACCEPTED** and adapted with `Python 3.12.4` and `schema 2.1.0`.

## Example 2: Verification Receipt Gate

**Input**:
- `pre_exit_code=1`, `post_exit_code=0`, `pre_signature="PydanticImportError..."`, `post_signature="OK: 18 passed"`

**Output**:
- `passed=True`, deterministic SHA-256 receipt digest recorded, remedy promoted to `verified`.
