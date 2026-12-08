#!/usr/bin/env python3
"""Unified Local & GitHub Actions CI Gate Validator (stdlib-only).

Verifies:
  1. JSON Schemas parse cleanly & all data/**/*.json conform to schema rules
  2. site/data/bundle.{json,js} are up to date with data/
  3. Zero PII / secrets / real UUIDs / Windows real-user paths across repo
  4. Zero broken relative Markdown links
  5. AGENTS.md < 100 lines & no duplicate GEMINI.md / CODEBUDDY.md
  6. Immutable research/raw/ archives match MANIFEST.md SHA-256 hashes
  7. All .agents/skills/*/SKILL.md conform to agentskills.io specification
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_site_data  # noqa: E402

DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}")
UUID_RX = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
WIN_USER_RX = re.compile(r"[A-Za-z]:\\Users\\(?!<user>|Public|Default\b)([A-Za-z0-9._-]+)\\")
SECRET_RX = re.compile(
    r"(BEGIN (?:OPENSSH|RSA|EC|DSA) PRIVATE KEY|"
    r"\bsk-[A-Za-z0-9]{20,}\b|\bAIza[0-9A-Za-z\-_]{30,}\b|\bghp_[A-Za-z0-9]{30,}\b)"
)
LINK_RX = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def check_tier0(doc: dict, name: str, errors: list[str]) -> None:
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
    valid_suites = {"fs_search", "shell_spawn", "sandbox", "path_hygiene", "package_cache", "ssh_tunnel"}
    valid_units = {"ms", "s", "count", "pass_rate_pct"}
    for i, m in enumerate(metrics):
        if m.get("suite") not in valid_suites:
            errors.append(f"{name}: metrics[{i}] invalid suite '{m.get('suite')}'")
        if m.get("unit") not in valid_units:
            errors.append(f"{name}: metrics[{i}] invalid unit '{m.get('unit')}'")
        if not isinstance(m.get("median"), (int, float)) or m["median"] < 0:
            errors.append(f"{name}: metrics[{i}] invalid median")
    for i, c in enumerate(doc.get("comparisons", [])):
        for k in ["id", "title", "category", "baseline_label", "baseline_val", "optimized_label", "optimized_val", "unit", "speedup_ratio"]:
            if k not in c:
                errors.append(f"{name}: comparisons[{i}] missing '{k}'")


def check_tier1(doc: dict, name: str, errors: list[str]) -> None:
    req = ["schema_version", "run_id", "experiment_id", "recorded_at", "design_mode", "task_summary", "billing_mode", "quality_gate", "arms"]
    for k in req:
        if k not in doc:
            errors.append(f"{name}: missing required key '{k}'")
    if doc.get("design_mode") not in {"paired-AB", "paired-BA", "single-acceptance"}:
        errors.append(f"{name}: invalid design_mode")
    if doc.get("billing_mode") not in {"estimated_public_price", "subscription_quota", "verified_invoice"}:
        errors.append(f"{name}: invalid billing_mode")
    qg = doc.get("quality_gate", {})
    if not isinstance(qg.get("passed"), bool) or not isinstance(qg.get("veto_triggered"), bool):
        errors.append(f"{name}: quality_gate booleans required")
    arms = doc.get("arms", [])
    if not isinstance(arms, list) or not arms:
        errors.append(f"{name}: arms must be non-empty list")
    for i, a in enumerate(arms):
        toks = a.get("tokens", {})
        for tk in ["fresh_input", "cache_read", "cache_write", "output"]:
            if not isinstance(toks.get(tk), int) or toks[tk] < 0:
                errors.append(f"{name}: arms[{i}].tokens.{tk} must be non-negative int")
        if not isinstance(a.get("cost_usd_est"), (int, float)) or a["cost_usd_est"] < 0:
            errors.append(f"{name}: arms[{i}].cost_usd_est must be non-negative number")


def check_compat(doc: dict, name: str, errors: list[str]) -> None:
    for k in ["schema_version", "updated_at", "reference_os_build", "entries"]:
        if k not in doc:
            errors.append(f"{name}: missing '{k}'")
    entries = doc.get("entries", [])
    if not isinstance(entries, list) or not entries:
        errors.append(f"{name}: entries must be non-empty list")
    for i, e in enumerate(entries):
        for k in ["harness_id", "harness_name", "tested_version", "recommended_track", "wsl2_isolation_compat", "cc_switch_dual_track", "evidence_grade", "verified_date"]:
            if k not in e:
                errors.append(f"{name}: entries[{i}] missing '{k}'")


def main() -> int:
    repo = Path(__file__).resolve().parent.parent
    errors: list[str] = []

    # 1. Schemas JSON parse check
    for sp in sorted((repo / "schemas").glob("*.json")):
        try:
            json.loads(sp.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Schema parse error {sp.name}: {exc}")

    # 2. Data schema validation
    t0_files = sorted((repo / "data" / "benchmarks" / "tier0").glob("*.json"))
    t1_files = sorted((repo / "data" / "benchmarks" / "tier1").glob("*.json"))
    if not t0_files:
        errors.append("No Tier 0 benchmark JSON files found under data/benchmarks/tier0/")
    for p in t0_files:
        check_tier0(json.loads(p.read_text(encoding="utf-8")), str(p.relative_to(repo)), errors)
    for p in t1_files:
        check_tier1(json.loads(p.read_text(encoding="utf-8")), str(p.relative_to(repo)), errors)

    compat_p = repo / "data" / "compatibility" / "harnesses-matrix.json"
    if compat_p.is_file():
        check_compat(json.loads(compat_p.read_text(encoding="utf-8")), str(compat_p.relative_to(repo)), errors)
    else:
        errors.append("Missing data/compatibility/harnesses-matrix.json")

    tl_p = repo / "data" / "timeline" / "iterations.json"
    if tl_p.is_file():
        tl_doc = json.loads(tl_p.read_text(encoding="utf-8"))
        if not tl_doc.get("milestones"):
            errors.append("data/timeline/iterations.json has empty milestones")
    else:
        errors.append("Missing data/timeline/iterations.json")

    pb_p = repo / "data" / "playbooks" / "optimization-playbooks.json"
    if pb_p.is_file():
        pb_doc = json.loads(pb_p.read_text(encoding="utf-8"))
        pb_items = pb_doc.get("items", [])
        if not pb_items:
            errors.append("data/playbooks/optimization-playbooks.json has empty items")
        valid_scopes = {"global-win", "global-wsl2", "codex", "deepseek-harness", "workbuddy", "antigravity", "zcode", "claude-code"}
        valid_prio = {"P0", "L1", "L2", "L3", "P3"}
        for i, item in enumerate(pb_items):
            if item.get("scope") not in valid_scopes:
                errors.append(f"playbooks[{i}] invalid scope '{item.get('scope')}'")
            if item.get("priority") not in valid_prio:
                errors.append(f"playbooks[{i}] invalid priority '{item.get('priority')}'")
            for k in ["id", "title_zh", "title_en", "why_zh", "why_en", "check_cmd", "fix_zh", "fix_en", "rollback_zh", "rollback_en"]:
                if not item.get(k):
                    errors.append(f"playbooks[{i}] missing '{k}'")
    else:
        errors.append("Missing data/playbooks/optimization-playbooks.json")

    obs_p = repo / "data" / "telemetry" / "six-harness-observational-profile.json"
    if obs_p.is_file():
        obs_doc = json.loads(obs_p.read_text(encoding="utf-8"))
        if not obs_doc.get("harnesses") or obs_doc.get("total_requests", 0) <= 0:
            errors.append("data/telemetry/six-harness-observational-profile.json missing harnesses or requests")
    else:
        errors.append("Missing data/telemetry/six-harness-observational-profile.json")

    # 3. Site bundle freshness check
    expected_bundle = build_site_data.build_bundle(repo)
    expected_json = json.dumps(expected_bundle, indent=2, ensure_ascii=False) + "\n"
    expected_js = "// Auto-generated by bench/build_site_data.py — DO NOT EDIT MANUALLY\nwindow.__WAO_DATA__ = " + expected_json.rstrip() + ";\n"
    b_json = repo / "site" / "data" / "bundle.json"
    b_js = repo / "site" / "data" / "bundle.js"
    if not b_json.is_file() or b_json.read_text(encoding="utf-8") != expected_json:
        errors.append("site/data/bundle.json is missing or stale (run: python -X utf8 bench/build_site_data.py)")
    if not b_js.is_file() or b_js.read_text(encoding="utf-8") != expected_js:
        errors.append("site/data/bundle.js is missing or stale (run: python -X utf8 bench/build_site_data.py)")

    # 4. AGENTS.md line count & no duplicate GEMINI.md / CODEBUDDY.md
    agents_lines = len((repo / "AGENTS.md").read_text(encoding="utf-8").splitlines())
    if agents_lines >= 100:
        errors.append(f"AGENTS.md has {agents_lines} lines (must be <100)")
    for dup in ["GEMINI.md", "CODEBUDDY.md"]:
        if (repo / dup).exists():
            errors.append(f"Forbidden duplicate instruction file in repo root: {dup}")

    # 5. Raw archives SHA-256 integrity
    manifest_txt = (repo / "research" / "raw" / "MANIFEST.md").read_text(encoding="utf-8")
    raw_hashes = {h.lower() for h in re.findall(r"\b([0-9a-fA-F]{64})\b", manifest_txt)}
    raw_files = sorted(p for p in (repo / "research" / "raw").iterdir() if p.is_file() and p.name != "MANIFEST.md")
    for rf in raw_files:
        h = hashlib.sha256(rf.read_bytes()).hexdigest().lower()
        if h not in raw_hashes:
            errors.append(f"Immutable raw archive SHA-256 mismatch: {rf.name}")

    # 6. Skills schema validation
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

    # 7. Zero PII / secret / real UUID / Windows real-user path check
    env_uname = os.environ.get("USERNAME", "")
    env_comp = os.environ.get("COMPUTERNAME", "")
    # Ignore GitHub Actions runner default names like "runneradmin" / "fv-az..."
    env_patterns = []
    if env_uname and env_uname.lower() not in {"runner", "runneradmin", "root", "user", "admin", "dev"}:
        env_patterns.append(("LOCAL_USERNAME", re.compile(re.escape(env_uname), re.I)))
    if env_comp and not env_comp.lower().startswith(("fv-az", "github", "runner")):
        env_patterns.append(("LOCAL_COMPUTERNAME", re.compile(re.escape(env_comp), re.I)))

    text_exts = {".md", ".txt", ".json", ".js", ".css", ".html", ".py", ".sh", ".ps1", ".yml", ".yaml", ".toml", ""}
    for p in repo.rglob("*"):
        rel = p.relative_to(repo)
        if not p.is_file() or rel.parts[0] in {".git", "local-snapshots"}:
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
        # Skip regex self-reference in validate_repo.py itself
        if rel.as_posix() != "bench/validate_repo.py":
            if WIN_USER_RX.search(txt):
                errors.append(f"Non-anonymized Windows user path hit in {rel}")
        for label, rx in env_patterns:
            if rx.search(txt):
                errors.append(f"{label} PII hit in {rel}")

    # 8. Relative Markdown link check
    for md in repo.rglob("*.md"):
        rel = md.relative_to(repo)
        if rel.parts[0] in {".git", "local-snapshots"}:
            continue
        if len(rel.parts) >= 2 and rel.parts[0] == "research" and rel.parts[1] == "raw":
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
        f"VALIDATION_PASSED tier0={len(t0_files)} tier1={len(t1_files)} "
        f"raw_sha256={len(raw_files)}/{len(raw_files)} agents_lines={agents_lines} "
        f"pii_hits=0 broken_links=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
