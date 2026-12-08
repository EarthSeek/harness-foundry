## PR Summary

- **Change type**: [ ] Tier 0 Benchmark Data · [ ] Tier 1 A/B Telemetry · [ ] Compatibility Matrix · [ ] Visual Dashboard · [ ] Agent Skill · [ ] Docs / ADR
- **Related Issue / Evidence ID**:

## Mandatory Verification Checklist

- [ ] Ran `python -X utf8 bench/build_site_data.py` (if `data/` or `.agents/skills/` changed)
- [ ] Ran `python -X utf8 bench/validate_repo.py` locally and confirmed `VALIDATION_PASSED`
- [ ] **Zero PII / Zero Secrets**: No real usernames, machine hostnames, real session UUIDs, API keys, or private repo paths
- [ ] **Honest Methodology**:
  - Tier 1 records separate `fresh_input`, `cache_read`, `cache_write`, `output` (no raw-output-token vanity claims)
  - Single runs are labeled `single-acceptance` (never presented as paired A/B proof)
  - No optimization relies on downgrading model tier, lowering reasoning effort, or disabling OS sandboxing
- [ ] `research/raw/` untouched (immutable SHA-256 archives)
