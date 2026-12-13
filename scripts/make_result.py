#!/usr/bin/env python3
"""Assemble the structured result.json and copy deliverables to /app/output.

Usage:
    python make_result.py CASE_JSON WORK_DIR OUTPUT_DIR [RESULT_EXTRA.json]

- ``CASE_JSON``  : /input/case.json (fact source for case_id + output_contract)
- ``WORK_DIR``   : /app/work (intermediate claims.json / spec.json / reports)
- ``OUTPUT_DIR`` : /app/output (final deliverables + result.json)
- ``RESULT_EXTRA.json`` : optional agent-written status/limitations/uncertainty/
  changes/main_result that carry the LLM's scientific judgement.

The output_contract and case_id are copied verbatim from CASE_JSON, never
invented. result.json stays valid even when rendering partially failed: status
and a ``limits``/``missing`` list record what was not delivered.
"""
import json
import os
import shutil
import sys

from gacommon import now_iso, save_json

SKILL_VERSION = "1.0.0"

COPY_FILES = [
    "abstract.svg", "abstract.png", "abstract.pdf", "thumbnail.png",
    "claims.json", "spec.json", "check_report.json", "export_log.json",
    "edit_log.json", "abstract.edited.svg",
]


def _load(path):
    if path and os.path.isfile(path):
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    return None


def _load_case(case_path):
    case = _load(case_path) or {}
    return case


def main(argv):
    if len(argv) < 4:
        print("usage: python make_result.py CASE_JSON WORK_DIR OUTPUT_DIR [RESULT_EXTRA.json]")
        return 2
    case_path, work_dir, out_dir = argv[1], argv[2], argv[3]
    extra_path = argv[4] if len(argv) > 4 else None

    os.makedirs(out_dir, exist_ok=True)
    case = _load_case(case_path)
    extra = _load(extra_path) or {}

    claims = _load(os.path.join(work_dir, "claims.json")) or []
    check = _load(os.path.join(work_dir, "check_report.json")) or {}
    export = _load(os.path.join(work_dir, "export_log.json")) or {}
    edit_log = _load(os.path.join(work_dir, "edit_log.json"))

    # Copy deliverables, tracking which actually exist.
    files = {}
    for name in COPY_FILES:
        src = os.path.join(work_dir, name)
        if os.path.isfile(src):
            dst = os.path.join(out_dir, name)
            shutil.copy2(src, dst)
            files[name] = name
    # Any extra files named by result_extra.files (e.g., edited source).
    for key, name in (extra.get("files") or {}).items():
        if name and os.path.isfile(os.path.join(work_dir, name)):
            shutil.copy2(os.path.join(work_dir, name), os.path.join(out_dir, name))
            files[key] = name

    status = extra.get("status")
    if status not in ("success", "partial", "failed"):
        # Derive an honest default: partial if we have an SVG but a check/export
        # gap; failed if nothing was rendered at all.
        if files.get("abstract.svg"):
            status = "partial" if not files.get("abstract.png") else "success"
        else:
            status = "failed"

    result = {
        "case_id": case.get("case_id"),
        "output_contract": case.get("output_contract"),
        "workorder": case.get("workorder"),
        "task_id": case.get("task_id"),
        "status": status,
        "version": SKILL_VERSION,
        "generated_at": now_iso(),
        "main_result": extra.get("main_result", {}),
        "files": files,
        "sources": extra.get("sources", []),
        "uncertainty": extra.get("uncertainty", []),
        "limitations": extra.get("limitations", []),
        "changes": extra.get("changes", []),
        "notes": extra.get("notes", ""),
        "claims": claims,
        "check_report": {
            "passed": check.get("passed"),
            "errors": check.get("errors", []),
            "warnings": check.get("warnings", []),
        },
        "export": {
            "backend": export.get("backend"),
            "png": export.get("png"),
            "pdf": export.get("pdf"),
            "success": export.get("success"),
            "errors": export.get("errors", []),
        },
        "edit_log": edit_log,
    }

    # Record missing deliverables explicitly (do not fabricate state).
    missing = []
    for name in ("abstract.svg", "abstract.png", "abstract.pdf"):
        if name not in files:
            missing.append(name)
    if missing:
        result["missing"] = missing
        result["limitations"] = list(result["limitations"]) + [
            "未交付/未生成: " + ", ".join(missing)]

    out_path = os.path.join(out_dir, "result.json")
    save_json(out_path, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
