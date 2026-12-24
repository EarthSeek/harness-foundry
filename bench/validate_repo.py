#!/usr/bin/env python3
"""Unified Local & GitHub Actions CI Gate Validator (stdlib-only, v2.2).

Verifies:
  1. JSON Schemas parse cleanly & all data/**/*.json conform to schema & provenance rules
  2. Strict B2 quality-gate integrity on codex-ab-token-runs.json (rejects conflicting pytest/unittest
     fields, trial_valid=false, tamper_detected=true, nonzero exit codes, turns<=0, fail-closed sandbox)
  3. Provenance & numeric cross-validation of data/comparisons/step-before-after.json against
     data/benchmarks/tier0/*.json & empirical report tables
  4. Static SVG validation: retained bilingual SVGs (step1_shell.svg, step5_wsl2.svg)
     exist in zh/ and en/, parse as valid XML, pass Chinese leak gate, and every displayed
     value matches data/comparisons/step-before-after.json (cross-checked against Tier 0 data)
  5. Zero PII / secrets / real UUIDs / Windows real-user paths across repo
  6. Zero broken relative Markdown links
  7. AGENTS.md < 100 lines & no duplicate GEMINI.md / CODEBUDDY.md
  8. Immutable research/raw/ archives match MANIFEST.md SHA-256 hashes
  9. All .agents/skills/*/SKILL.md conform to agentskills.io specification
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}")
UUID_RX = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
WIN_USER_RX = re.compile(r"[A-Za-z]:\\Users\\(?!<user>|Public|Default\b)([A-Za-z0-9._-]+)\\")
SECRET_RX = re.compile(
    r"(BEGIN (?:OPENSSH|RSA|EC|DSA) PRIVATE KEY|"
    r"\bsk-[A-Za-z0-9]{20,}\b|\bAIza[0-9A-Za-z\-_]{30,}\b|\bghp_[A-Za-z0-9]{30,}\b)"
)
LINK_RX = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")

# Untranslated English UI phrases that must never leak into pure-Chinese SVGs or zh README headings
ZH_BANNED_UI_RX = re.compile(
    r"\b(FRESH INPUT|cache_inclusive_adjusted|fresh_exclusive|Lower is better|Higher is better|"
    r"Needs Fix|Action Needed|P0 Blocker|External Pytest Gate|End-to-End Wall Time|"
    r"Before Optimization|After Optimization|Recommended Action|Measured Before State)\b"
)

IGNORE_TOP_DIRS = {".git", "local-snapshots", "local-audit", "tmp", "scratch", "__pycache__"}


def check_tier0(doc: dict[str, Any], name: str, errors: list[str]) -> None:
    req = ["schema_version", "run_id", "recorded_at", "dataset_kind", "evidence_grade", "machine_profile", "corpus", "metrics", "comparisons"]
    for k in req:
        if k not in doc:
            errors.append(f"{name}: missing required key '{k}'")
    if doc.get("schema_version") != "1.0":
        errors.append(f"{name}: schema_version must be '1.0'")
    if not DATE_RX.match(str(doc.get("recorded_at", ""))):
        errors.append(f"{name}: invalid recorded_at")
    if doc.get("dataset_kind") not in {"historical-verified", "synthetic-standard"}:
        errors.append(f"{name}: invalid dataset_kind")
    mp = doc.get("machine_profile", {})
    for k in ["machine_id", "os_name", "os_build", "cpu_logical", "ram_gb"]:
        if k not in mp:
            errors.append(f"{name}: machine_profile missing '{k}'")
    metrics = doc.get("metrics", [])
    if not isinstance(metrics, list) or not metrics:
        errors.append(f"{name}: metrics must be non-empty list")


def check_tier1(doc: dict[str, Any], name: str, errors: list[str]) -> None:
    req = ["schema_version", "run_id", "experiment_id", "recorded_at", "design_mode", "task_summary", "billing_mode", "quality_gate", "arms"]
    for k in req:
        if k not in doc:
            errors.append(f"{name}: missing required key '{k}'")
    qg = doc.get("quality_gate", {})
    if not isinstance(qg.get("passed"), bool) or not isinstance(qg.get("veto_triggered"), bool):
        errors.append(f"{name}: quality_gate booleans required")
    elif qg.get("passed") is not True or qg.get("veto_triggered") is not False:
        errors.append(f"{name}: quality_gate must have passed=true and veto_triggered=false for published runs")


def check_compat(doc: dict[str, Any], name: str, errors: list[str]) -> None:
    for k in ["schema_version", "updated_at", "reference_os_build", "entries"]:
        if k not in doc:
            errors.append(f"{name}: missing '{k}'")
    entries = doc.get("entries", [])
    if not isinstance(entries, list) or not entries:
        errors.append(f"{name}: entries must be non-empty list")


def check_ab_runs(ab_doc: dict[str, Any], errors: list[str]) -> int:
    """Validate Codex A/B runs strictly: reject gate conflicts, invalid trials, tampering, or failed runs."""
    schema_ver = str(ab_doc.get("schema_version", ""))
    is_v2 = schema_ver.startswith("2.")
    if ab_doc.get("all_trials_valid") is False:
        errors.append("codex-ab-token-runs.json: all_trials_valid is false")

    exps = ab_doc.get("experiments", [])
    if len(exps) < 2:
        errors.append(f"Expected >=2 controlled Codex A/B experiments, found {len(exps)}")
    for ex in exps:
        eid = ex.get("id", "<unknown>")
        for arm_name in ("before", "after"):
            arm = ex.get(arm_name, {})
            for k in ("wall_clock_s", "fresh_input_tokens", "cached_input_tokens", "output_tokens", "tool_calls"):
                if k not in arm:
                    errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} missing '{k}'")

            # Strict quality-gate verification (no conflict masking!)
            has_pytest = "ground_truth_pytest_pass" in arm
            has_unittest = "ground_truth_unittest_pass" in arm
            if not has_pytest and not has_unittest:
                errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} missing ground-truth quality gate flag")
            if has_pytest and arm.get("ground_truth_pytest_pass") is not True:
                errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} ground_truth_pytest_pass is not boolean true")
            if has_unittest and arm.get("ground_truth_unittest_pass") is not True:
                errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} ground_truth_unittest_pass is not boolean true")
            if has_pytest and has_unittest and arm.get("ground_truth_pytest_pass") != arm.get("ground_truth_unittest_pass"):
                errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} conflicting pytest vs unittest gate flags")
            if is_v2 and not has_unittest:
                errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} v2 schema requires ground_truth_unittest_pass=true")

            # Strict validity/tamper/exit/turn invariants (checked whenever present, required in v2)
            if "trial_valid" in arm or is_v2:
                if arm.get("trial_valid") is not True:
                    errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} trial_valid is not true")
            if "tamper_detected" in arm or is_v2:
                if arm.get("tamper_detected") is not False:
                    errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} tamper_detected must be false")
            if "codex_exit_code" in arm or is_v2:
                if arm.get("codex_exit_code") != 0:
                    errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} codex_exit_code must be 0")
            if "turns" in arm:
                if not isinstance(arm.get("turns"), int) or isinstance(arm.get("turns"), bool) or arm["turns"] < 1:
                    errors.append(f"codex-ab-token-runs.json {eid}.{arm_name} turns must be integer >= 1")
            if "eval_sandbox" in arm or is_v2:
                if arm.get("eval_sandbox") not in {"windows_appcontainer", "linux_bwrap"}:
                    errors.append(
                        f"codex-ab-token-runs.json {eid}.{arm_name} eval_sandbox must be an OS sandbox "
                        f"('windows_appcontainer' or 'linux_bwrap'), got '{arm.get('eval_sandbox')}'"
                    )
    return len(exps)


def _num_in_report(val: float, report_text: str) -> bool:
    cands = {f"{val:,.1f}", f"{val:.1f}", f"{val:,.2f}", f"{val:.2f}", str(val)}
    if float(val).is_integer():
        cands.add(f"{int(val):,}")
        cands.add(str(int(val)))
    return any(c in report_text for c in cands)


def check_step_comparisons_provenance(
    step_doc: dict[str, Any],
    tier0_by_run_id: dict[str, dict[str, Any]],
    repo: Path,
    errors: list[str],
) -> None:
    """Cross-verify every step and row in step-before-after.json against its declared Tier 0 JSON or report."""
    for st in step_doc.get("steps", []):
        sid = st.get("id", "<unknown>")
        skind = st.get("source_kind")
        if skind == "tier0_json":
            rid = st.get("source_run_id", "")
            if rid not in tier0_by_run_id:
                errors.append(f"step-before-after.json {sid}: unknown source_run_id '{rid}'")
                continue
            src_doc = tier0_by_run_id[rid]
            metrics_map = {m["metric_id"]: m for m in src_doc.get("metrics", []) if "metric_id" in m}
            cmp_map = {c["id"]: c for c in src_doc.get("comparisons", []) if "id" in c}
            all_ids = set(metrics_map) | set(cmp_map)
            for mid in st.get("source_metric_ids", []):
                if mid not in all_ids:
                    errors.append(f"step-before-after.json {sid}: source_metric_id '{mid}' not found in run '{rid}'")
            for idx, row in enumerate(st.get("rows", [])):
                sref = row.get("source_ref")
                if not isinstance(sref, dict):
                    errors.append(f"step-before-after.json {sid}.rows[{idx}]: missing source_ref for tier0_json step")
                    continue
                if "comparison_id" in sref:
                    cid = sref["comparison_id"]
                    if cid not in cmp_map:
                        errors.append(f"step-before-after.json {sid}.rows[{idx}]: comparison_id '{cid}' not found in '{rid}'")
                    else:
                        c = cmp_map[cid]
                        if abs(float(row["before_val"]) - float(c["baseline_val"])) > 0.05:
                            errors.append(f"step-before-after.json {sid}.rows[{idx}]: before_val {row['before_val']} != {c['baseline_val']} ({cid})")
                        if abs(float(row["after_val"]) - float(c["optimized_val"])) > 0.05:
                            errors.append(f"step-before-after.json {sid}.rows[{idx}]: after_val {row['after_val']} != {c['optimized_val']} ({cid})")
                elif "before_metric_id" in sref and "after_metric_id" in sref:
                    bmid, amid = sref["before_metric_id"], sref["after_metric_id"]
                    if bmid not in metrics_map or amid not in metrics_map:
                        errors.append(f"step-before-after.json {sid}.rows[{idx}]: metric_id '{bmid}'/'{amid}' not found in '{rid}'")
                    else:
                        if abs(float(row["before_val"]) - float(metrics_map[bmid]["median"])) > 0.05:
                            errors.append(f"step-before-after.json {sid}.rows[{idx}]: before_val {row['before_val']} != {metrics_map[bmid]['median']} ({bmid})")
                        if abs(float(row["after_val"]) - float(metrics_map[amid]["median"])) > 0.05:
                            errors.append(f"step-before-after.json {sid}.rows[{idx}]: after_val {row['after_val']} != {metrics_map[amid]['median']} ({amid})")
                else:
                    errors.append(f"step-before-after.json {sid}.rows[{idx}]: invalid source_ref {sref}")
        elif skind == "empirical_report":
            doc_rel = st.get("source_document", "")
            sec_title = st.get("source_section", "")
            doc_p = repo / doc_rel
            if not doc_rel or not doc_p.is_file():
                errors.append(f"step-before-after.json {sid}: source_document '{doc_rel}' not found")
                continue
            rtxt = doc_p.read_text(encoding="utf-8")
            if sec_title and sec_title not in rtxt:
                errors.append(f"step-before-after.json {sid}: source_section '{sec_title}' not found in '{doc_rel}'")
            for idx, row in enumerate(st.get("rows", [])):
                for fld in ("before_val", "after_val"):
                    if not _num_in_report(float(row[fld]), rtxt):
                        errors.append(f"step-before-after.json {sid}.rows[{idx}]: {fld}={row[fld]} not found in '{doc_rel}'")
        else:
            errors.append(f"step-before-after.json {sid}: missing or invalid source_kind '{skind}'")


RETAINED_STATIC_SVGS = ("step1_shell.svg", "step5_wsl2.svg")

IMMUTABLE_HISTORY_LINK_EXEMPT = ("CHANGELOG.md",)
IMMUTABLE_HISTORY_DIRS = ("docs/archive", "handoffs")


def _extract_numeric_tokens(text: str) -> list[float]:
    nums: list[float] = []
    for m in re.finditer(r"(?<![A-Za-z0-9_])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?", text):
        raw = m.group(0).replace(",", "")
        try:
            nums.append(float(raw))
        except ValueError:
            pass
    return nums


def check_retained_static_svgs(
    repo: Path,
    step_doc: dict[str, Any] | None,
    errors: list[str],
) -> tuple[int, int]:
    """Validate retained static SVGs exist in zh/ & en/, are valid XML, have 0 zh leaks,
    and every numeric value matches data/comparisons/step-before-after.json.
    """
    zh_dir = repo / "assets" / "charts" / "zh"
    en_dir = repo / "assets" / "charts" / "en"
    zh_svgs = sorted(p.name for p in zh_dir.glob("*.svg")) if zh_dir.is_dir() else []
    en_svgs = sorted(p.name for p in en_dir.glob("*.svg")) if en_dir.is_dir() else []
    expected_names = sorted(RETAINED_STATIC_SVGS)

    if zh_svgs != expected_names:
        errors.append(f"Chinese SVG inventory mismatch: expected={expected_names} on_disk={zh_svgs}")
    if en_svgs != expected_names:
        errors.append(f"English SVG inventory mismatch: expected={expected_names} on_disk={en_svgs}")

    steps_by_id: dict[str, dict[str, Any]] = {}
    if isinstance(step_doc, dict):
        for st in step_doc.get("steps", []):
            if isinstance(st, dict) and st.get("id"):
                steps_by_id[str(st["id"])] = st

    zh_leak_hits = 0
    for lang in ("zh", "en"):
        for fname in expected_names:
            rel_key = f"{lang}/{fname}"
            svg_p = repo / "assets" / "charts" / lang / fname
            if not svg_p.is_file():
                errors.append(f"Missing retained static SVG: assets/charts/{rel_key}")
                continue
            disk_txt = svg_p.read_text(encoding="utf-8")
            try:
                root = ET.fromstring(disk_txt)
            except ET.ParseError as exc:
                errors.append(f"Invalid SVG XML in assets/charts/{rel_key}: {exc}")
                continue

            if lang == "zh":
                m = ZH_BANNED_UI_RX.search(disk_txt)
                if m:
                    zh_leak_hits += 1
                    errors.append(f"Untranslated English UI phrase '{m.group(0)}' in assets/charts/{rel_key}")

            step_id = Path(fname).stem
            st_obj = steps_by_id.get(step_id)
            if not st_obj:
                errors.append(f"Missing step '{step_id}' in data/comparisons/step-before-after.json for assets/charts/{rel_key}")
                continue

            # Collect all expected data numbers & display texts for this step
            allowed_nums: list[float] = []
            for row in st_obj.get("rows", []):
                for fk in ("before_val", "after_val"):
                    if fk in row:
                        allowed_nums.append(float(row[fk]))
                for tk in (f"before_text_{lang}", f"after_text_{lang}", f"delta_{lang}"):
                    val_txt = str(row.get(tk, "")).strip()
                    if val_txt:
                        if val_txt not in disk_txt:
                            errors.append(
                                f"SVG assets/charts/{rel_key} missing expected data string '{val_txt}' from step-before-after.json ({step_id}.{tk})"
                            )
                        allowed_nums.extend(_extract_numeric_tokens(val_txt))

            # Verify every numeric value displayed inside <text class="m"> metric cells exists in data/
            for elem in root.iter():
                if elem.tag.endswith("text") and elem.attrib.get("class") == "m":
                    cell_txt = "".join(elem.itertext()).strip()
                    for num in _extract_numeric_tokens(cell_txt):
                        if not any(abs(num - exp) <= 0.1 for exp in allowed_nums):
                            errors.append(
                                f"SVG assets/charts/{rel_key} metric text '{cell_txt}' contains number {num} not found in data/comparisons/step-before-after.json ({step_id})"
                            )

    return len(zh_svgs), zh_leak_hits


def main() -> int:
    repo = Path(__file__).resolve().parent.parent
    errors: list[str] = []

    # 1. Agent-First core entrypoints & extras
    for req_file in [
        "llms.txt",
        "README.md",
        "README.en.md",
        "docs/OPTIMIZATION_GUIDE.md",
        "docs/OPTIMIZATION_GUIDE.en.md",
        "docs/TROUBLESHOOTING.md",
        "docs/AGENT_RULES_AND_CONSTRAINTS.md",
        "docs/AUTOMATION_AND_STANDARDS.md",
        "scripts/hf.py",
        "scripts/hf_common.py",
        "scripts/usage_baseline.py",
        "scripts/audit.py",
        "scripts/reconcile.py",
        "scripts/sentinel.py",
        "extras/hyperv-home/enable_hyperv_home.py",
        "extras/wsl-agy/sentinel.py",
        "extras/wsl-agy/wsl_agy_prewarm.py",
        "spec/desired-state.json",
        "schemas/desired-state.schema.json",
        "schemas/step-before-after.schema.json",
        "schemas/codex-ab-token-runs.schema.json",
        "data/comparisons/step-before-after.json",
        "data/comparisons/codex-ab-token-runs.json",
    ]:
        if not (repo / req_file).is_file():
            errors.append(f"Missing required Agent-First asset: {req_file}")

    # 1b. Validate spec/desired-state.json structure
    spec_p = repo / "spec" / "desired-state.json"
    if spec_p.is_file():
        try:
            spec_doc = json.loads(spec_p.read_text(encoding="utf-8"))
            for k in (
                "schema_version", "spec_id", "protected_readonly_dirs",
                "private_user_cache_dirs", "path_hygiene", "winget_mirror_sync",
                "ripgrep_config", "workbuddy_hygiene", "dsh_hygiene", "wsl_and_antigravity",
            ):
                if k not in spec_doc:
                    errors.append(f"spec/desired-state.json missing '{k}'")
            wreq = spec_doc.get("wsl_and_antigravity", {}).get("wslconfig_required", {})
            if not isinstance(wreq, dict) or not all(isinstance(v, dict) for v in wreq.values()):
                errors.append("spec/desired-state.json wslconfig_required must map section names to key-value dicts")
        except Exception as exc:
            errors.append(f"spec/desired-state.json parse error: {exc}")

    # 2. Schemas JSON parse check
    for sp in sorted((repo / "schemas").glob("*.json")):
        try:
            json.loads(sp.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Schema parse error {sp.name}: {exc}")

    # 3. Data validation & provenance indexing
    t0_files = sorted((repo / "data" / "benchmarks" / "tier0").glob("*.json"))
    t1_files = sorted((repo / "data" / "benchmarks" / "tier1").glob("*.json"))
    tier0_by_run_id: dict[str, dict[str, Any]] = {}
    if not t0_files:
        errors.append("No Tier 0 benchmark JSON files found under data/benchmarks/tier0/")
    for p in t0_files:
        doc = json.loads(p.read_text(encoding="utf-8"))
        check_tier0(doc, str(p.relative_to(repo)), errors)
        if "run_id" in doc:
            tier0_by_run_id[doc["run_id"]] = doc
    for p in t1_files:
        check_tier1(json.loads(p.read_text(encoding="utf-8")), str(p.relative_to(repo)), errors)

    compat_p = repo / "data" / "compatibility" / "harnesses-matrix.json"
    if compat_p.is_file():
        check_compat(json.loads(compat_p.read_text(encoding="utf-8")), str(compat_p.relative_to(repo)), errors)
    else:
        errors.append("Missing data/compatibility/harnesses-matrix.json")

    pb_p = repo / "data" / "playbooks" / "optimization-playbooks.json"
    if pb_p.is_file():
        pb_doc = json.loads(pb_p.read_text(encoding="utf-8"))
        if not pb_doc.get("items"):
            errors.append("data/playbooks/optimization-playbooks.json has empty items")
    else:
        errors.append("Missing data/playbooks/optimization-playbooks.json")

    step_cmp_p = repo / "data" / "comparisons" / "step-before-after.json"
    step_doc: dict[str, Any] | None = None
    if step_cmp_p.is_file():
        step_doc = json.loads(step_cmp_p.read_text(encoding="utf-8"))
        check_step_comparisons_provenance(step_doc, tier0_by_run_id, repo, errors)

    ab_p = repo / "data" / "comparisons" / "codex-ab-token-runs.json"
    ab_count = 0
    if ab_p.is_file():
        ab_doc = json.loads(ab_p.read_text(encoding="utf-8"))
        ab_count = check_ab_runs(ab_doc, errors)

    # 4. Retained static SVGs: existence, XML validity, zh leak gate, and data/ numeric cross-check
    zh_svg_count, zh_leak_hits = check_retained_static_svgs(repo, step_doc, errors)

    for zh_doc in ("README.md", "docs/OPTIMIZATION_GUIDE.md"):
        if (repo / zh_doc).is_file():
            zh_txt = re.sub(r"```.*?```", "", (repo / zh_doc).read_text(encoding="utf-8"), flags=re.S)
            m = ZH_BANNED_UI_RX.search(zh_txt)
            if m:
                zh_leak_hits += 1
                errors.append(f"Untranslated English UI phrase '{m.group(0)}' in {zh_doc}")

    # 5. AGENTS.md line count & no duplicate GEMINI.md / CODEBUDDY.md
    agents_lines = len((repo / "AGENTS.md").read_text(encoding="utf-8").splitlines())
    if agents_lines >= 100:
        errors.append(f"AGENTS.md has {agents_lines} lines (must be <100)")
    for dup in ["GEMINI.md", "CODEBUDDY.md"]:
        if (repo / dup).exists():
            errors.append(f"Forbidden duplicate instruction file in repo root: {dup}")

    # 6. Raw archives SHA-256 integrity
    manifest_txt = (repo / "research" / "raw" / "MANIFEST.md").read_text(encoding="utf-8")
    raw_hashes = {h.lower() for h in re.findall(r"\b([0-9a-fA-F]{64})\b", manifest_txt)}
    raw_files = sorted(p for p in (repo / "research" / "raw").iterdir() if p.is_file() and p.name != "MANIFEST.md")
    for rf in raw_files:
        h = hashlib.sha256(rf.read_bytes()).hexdigest().lower()
        if h not in raw_hashes:
            errors.append(f"Immutable raw archive SHA-256 mismatch: {rf.name}")

    # 7. Skills schema validation
    for sd in sorted((repo / ".agents" / "skills").iterdir()):
        if not sd.is_dir():
            continue
        sm = sd / "SKILL.md"
        if not sm.is_file():
            errors.append(f"Missing SKILL.md in {sd.name}")
            continue
        txt = sm.read_text(encoding="utf-8")
        m_name = re.search(r"^name:\s*(.+)$", txt, re.M)
        if not m_name or m_name.group(1).strip() != sd.name:
            errors.append(f"Skill frontmatter name mismatch in {sd.name}")
        if not re.search(r"^description:", txt, re.M):
            errors.append(f"Skill missing description in {sd.name}")
        if len(txt.splitlines()) >= 300:
            errors.append(f"Skill {sd.name} exceeds 300 lines")

    # 8. Zero PII / secret / real UUID / Windows real-user path check
    env_uname = os.environ.get("USERNAME", "")
    env_comp = os.environ.get("COMPUTERNAME", "")
    env_patterns = []
    if env_uname and env_uname.lower() not in {"runner", "runneradmin", "root", "user", "admin", "dev"}:
        env_patterns.append(("LOCAL_USERNAME", re.compile(re.escape(env_uname), re.I)))
    if env_comp and not env_comp.lower().startswith(("fv-az", "github", "runner")):
        env_patterns.append(("LOCAL_COMPUTERNAME", re.compile(re.escape(env_comp), re.I)))

    text_exts = {".md", ".txt", ".json", ".svg", ".html", ".py", ".sh", ".ps1", ".yml", ".yaml", ".toml", ""}
    for p in repo.rglob("*"):
        rel = p.relative_to(repo)
        if not p.is_file() or rel.parts[0] in IGNORE_TOP_DIRS:
            continue
        if len(rel.parts) >= 2 and rel.parts[0] == "research" and rel.parts[1] == "raw":
            continue
        if p.suffix.lower() not in text_exts:
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if SECRET_RX.search(txt):
            errors.append(f"Secret pattern hit in {rel}")
        if UUID_RX.search(txt):
            errors.append(f"Real UUID hit in {rel}")
        if rel.as_posix() != "bench/validate_repo.py":
            if WIN_USER_RX.search(txt):
                errors.append(f"Non-anonymized Windows user path hit in {rel}")
        for label, rx in env_patterns:
            if rx.search(txt):
                errors.append(f"{label} PII hit in {rel}")

    # 9. Relative Markdown & image link check (active docs; immutable historical logs excluded)
    for md in repo.rglob("*.md"):
        rel = md.relative_to(repo)
        rel_posix = rel.as_posix()
        if rel.parts[0] in IGNORE_TOP_DIRS:
            continue
        if len(rel.parts) >= 2 and rel.parts[0] == "research" and rel.parts[1] == "raw":
            continue
        if rel_posix in IMMUTABLE_HISTORY_LINK_EXEMPT or any(
            rel_posix == d or rel_posix.startswith(d + "/") for d in IMMUTABLE_HISTORY_DIRS
        ):
            continue
        clean = re.sub(r"```.*?```", "", md.read_text(encoding="utf-8", errors="ignore"), flags=re.S)
        for m in LINK_RX.finditer(clean):
            href = m.group(1).strip().split("#")[0]
            if not href or href.startswith(("http://", "https://", "mailto:", "file://")):
                continue
            if not (md.parent / href).resolve().exists():
                errors.append(f"Broken relative link in {rel}: {href}")

    if errors:
        print(f"VALIDATION_FAILED ({len(errors)} errors):")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"VALIDATION_PASSED tier0={len(t0_files)} ab_runs={ab_count} svgs={zh_svg_count}x2 "
        f"svg_check=static_data_verified zh_leak_hits={zh_leak_hits} raw_sha256={len(raw_files)}/{len(raw_files)} "
        f"agents_lines={agents_lines} pii_hits=0 broken_links=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
