## PR Summary / 变更摘要

- **Change type**: [ ] Script / Reconciler / Sentinel · [ ] Tier 0 Benchmark · [ ] Tier 1 A/B Telemetry · [ ] Compatibility Matrix / Playbook · [ ] Agent Skill · [ ] Docs / Prompt / Template
- **Related Issue / Evidence ID**:

## Mandatory Verification Checklist / 必检门禁清单

- [ ] Ran `python -B -X utf8 scripts/generate_repo_charts.py` (if `data/comparisons/` or chart logic changed)
- [ ] Ran `python -B -X utf8 bench/validate_repo.py` locally and confirmed `VALIDATION_PASSED` (`zh_leak_hits=0`, `broken_links=0`, `pii_hits=0`)
- [ ] Ran `python -B -X utf8 -m unittest discover -s tests -v` locally with zero failures
- [ ] **Zero PII / Zero Secrets**: No real usernames, machine hostnames, real session UUIDs, API keys, private plugins, or local workstation paths
- [ ] **Honest Methodology & Security Boundaries**:
  - Tier 1 v2 A/B records require `eval_sandbox` in `windows_appcontainer` or `linux_bwrap` and separate `fresh_input_tokens`, `cached_input_tokens`, `output_tokens`, `wall_clock_s`
  - Single runs are labeled `single-acceptance` (never presented as paired A/B proof)
  - No optimization relies on downgrading model tier, lowering reasoning effort, or disabling OS sandboxing / Windows Defender
- [ ] `research/raw/` untouched (immutable SHA-256 archives)
