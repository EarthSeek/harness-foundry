#!/usr/bin/env python3
"""Unified Local & GitHub Actions CI Gate Validator (stdlib-only).

Verifies:
  1. JSON Schemas parse cleanly & all data/**/*.json conform to schema rules
  2. Agent-First entrypoints exist (`llms.txt`, `README.md`, `README.en.md`, `scripts/audit.py`)
  3. Bilingual comparison SVGs (`assets/charts/zh/*.svg` & `assets/charts/en/*.svg`) have 1:1 parity & valid XML
  4. Chinese Localization Gate (`zh_leak_hits=0`): zero untranslated English UI labels in Chinese charts/README
  5. Zero PII / secrets / real UUIDs / Windows real-user paths across repo
  6. Zero broken relative Markdown links
  7. AGENTS.md < 100 lines & no duplicate GEMINI.md / CODEBUDDY.md
  8. Immutable research/raw/ archives match MANIFEST.md SHA-256 hashes
  9. All .agents/skills/*/SKILL.md conform to agentskills.io specification
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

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


def check_tier1(doc: dict, name: str, errors: list[str]) -> None:
    req = ["schema_version", "run_id", "experiment_id", "recorded_at", "design_mode", "task_summary", "billing_mode", "quality_gate", "arms"]
    for k in req:
        if k not in doc:
            errors.append(f"{name}: missing required key '{k}'")
    qg = doc.get("quality_gate", {})
    if not isinstance(qg.get("passed"), bool) or not isinstance(qg.get("veto_triggered"), bool):
        errors.append(f"{name}: quality_gate booleans required")
    elif qg.get("passed") is not True or qg.get("veto_triggered") is not False:
        errors.append(f"{name}: quality_gate must have passed=true and veto_triggered=false for published runs")


def check_compat(doc: dict, name: str, errors: list[str]) -> None:
    for k in ["schema_version", "updated_at", "reference_os_build", "entries"]:
        if k not in doc:
            errors.append(f"{name}: missing '{k}'")
    entries = doc.get("entries", [])
    if not isinstance(entries, list) or not entries:
        errors.append(f"{name}: entries must be non-empty list")


def main() -> int:
    repo = Path(__file__).resolve().parent.parent
    errors: list[str] = []

    # 1. Agent-First core entrypoints
    for req_file in [
        "llms.txt",
        "README.md",
        "README.en.md",
        "scripts/audit.py",
        "scripts/render_visuals.py",
        "scripts/generate_repo_charts.py",
        "scripts/reconcile.py",
        "scripts/sentinel.py",
        "spec/desired-state.json",
        "schemas/desired-state.schema.json",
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

    # 3. Data validation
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

    pb_p = repo / "data" / "playbooks" / "optimization-playbooks.json"
    if pb_p.is_file():
        pb_doc = json.loads(pb_p.read_text(encoding="utf-8"))
        if not pb_doc.get("items"):
            errors.append("data/playbooks/optimization-playbooks.json has empty items")
    else:
        errors.append("Missing data/playbooks/optimization-playbooks.json")

    ab_p = repo / "data" / "comparisons" / "codex-ab-token-runs.json"
    ab_count = 0
    if ab_p.is_file():
        ab_doc = json.loads(ab_p.read_text(encoding="utf-8"))
        exps = ab_doc.get("experiments", [])
        ab_count = len(exps)
        if ab_count < 2:
            errors.append(f"Expected >=2 controlled Codex A/B experiments, found {ab_count}")
        for ex in exps:
            for arm_name in ("before", "after"):
                arm = ex.get(arm_name, {})
                for k in ("wall_clock_s", "fresh_input_tokens", "cached_input_tokens", "output_tokens", "tool_calls"):
                    if k not in arm:
                        errors.append(f"codex-ab-token-runs.json {ex.get('id')}.{arm_name} missing '{k}'")
                gate_val = arm.get("ground_truth_pytest_pass", arm.get("ground_truth_unittest_pass"))
                if gate_val is not True:
                    errors.append(f"codex-ab-token-runs.json {ex.get('id')}.{arm_name} failed ground-truth quality gate")

    # 4. Bilingual SVGs 1:1 parity + valid XML + Chinese leak gate
    zh_dir = repo / "assets" / "charts" / "zh"
    en_dir = repo / "assets" / "charts" / "en"
    zh_svgs = sorted(p.name for p in zh_dir.glob("*.svg")) if zh_dir.is_dir() else []
    en_svgs = sorted(p.name for p in en_dir.glob("*.svg")) if en_dir.is_dir() else []
    if not zh_svgs:
        errors.append("No Chinese comparison SVGs found under assets/charts/zh/")
    if zh_svgs != en_svgs:
        errors.append(f"Bilingual SVG parity mismatch: zh={zh_svgs} vs en={en_svgs}")

    zh_leak_hits = 0
    for lang_dir in (zh_dir, en_dir):
        if not lang_dir.is_dir():
            continue
        for svg_p in sorted(lang_dir.glob("*.svg")):
            txt = svg_p.read_text(encoding="utf-8")
            try:
                ET.fromstring(txt)
            except ET.ParseError as exc:
                errors.append(f"Invalid SVG XML in {svg_p.relative_to(repo)}: {exc}")
            if lang_dir == zh_dir:
                m = ZH_BANNED_UI_RX.search(txt)
                if m:
                    zh_leak_hits += 1
                    errors.append(f"Untranslated English UI phrase '{m.group(0)}' in {svg_p.relative_to(repo)}")

    if (repo / "README.md").is_file():
        zh_readme = re.sub(r"```.*?```", "", (repo / "README.md").read_text(encoding="utf-8"), flags=re.S)
        m = ZH_BANNED_UI_RX.search(zh_readme)
        if m:
            zh_leak_hits += 1
            errors.append(f"Untranslated English UI phrase '{m.group(0)}' in README.md")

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

    # 9. Relative Markdown & image link check
    for md in repo.rglob("*.md"):
        rel = md.relative_to(repo)
        if rel.parts[0] in IGNORE_TOP_DIRS:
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
        f"VALIDATION_PASSED tier0={len(t0_files)} ab_runs={ab_count} svgs={len(zh_svgs)}x2 "
        f"zh_leak_hits={zh_leak_hits} raw_sha256={len(raw_files)}/{len(raw_files)} "
        f"agents_lines={agents_lines} pii_hits=0 broken_links=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
