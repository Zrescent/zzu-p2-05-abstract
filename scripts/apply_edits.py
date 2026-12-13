#!/usr/bin/env python3
"""Apply targeted, source-preserving edits to an existing SVG.

Usage:
    python apply_edits.py INPUT.svg EDITS.json [OUT.svg]

Reads a JSON list of edits, applies each to the element identified by its
stable ``id`` (or by matching text content), and re-serializes the SVG. All
unrelated elements, layers, ids and attributes are preserved; the XML is
re-serialized (so comments/PIs/whitespace are normalized, not lost semantics).
A ``edit_log.json`` records before/after and the reason for each edit so the
change is independently reviewable.

Edit operations (``op``):
  set_attr     target=id, attr, value        -> set an SVG attribute
  set_text     target=id, text               -> replace a <text> element's content
  replace_text find, replace                 -> replace by text-content match
  translate    target=id, dx, dy             -> shift x/y (or add transform)
  remove       target=id                     -> delete the element subtree
  insert_after after=id, xml                 -> insert a fragment after the node
"""
import json
import os
import sys
import xml.etree.ElementTree as ET

from gacommon import now_iso, save_json, save_text

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def _find_by_id(root, target):
    for el in root.iter():
        if el.get("id") == target:
            return el
    return None


def _find_text(root, text):
    for el in root.iter():
        if el.tag == "{%s}text" % SVG_NS and (el.text or "") == text:
            return el
    return None


def apply_edits(root, edits):
    log = []
    for i, edit in enumerate(edits):
        op = edit.get("op")
        entry = {"index": i, "op": op, "ok": False, "reason": edit.get("reason", "")}
        try:
            if op == "set_attr":
                el = _find_by_id(root, edit.get("target"))
                if el is None:
                    entry["error"] = "target not found: {}".format(edit.get("target"))
                else:
                    target = el
                    # A <g> wrapper (e.g. a "node") holds the editable shape as
                    # its first child; apply the attribute there.
                    if el.tag == "{%s}g" % SVG_NS:
                        for child in el:
                            target = child
                            break
                    entry["before"] = target.get(edit["attr"])
                    target.set(edit["attr"], str(edit["value"]))
                    entry["after"] = str(edit["value"])
                    entry["ok"] = True
            elif op == "set_text":
                el = _find_by_id(root, edit.get("target"))
                if el is None:
                    entry["error"] = "target not found: {}".format(edit.get("target"))
                else:
                    target = el
                    # A <g> wrapper (e.g. a "node") has its label on a child
                    # <text>; descend to it so the label changes, not the group.
                    if el.tag == "{%s}g" % SVG_NS:
                        for d in el.iter():
                            if d.tag == "{%s}text" % SVG_NS:
                                target = d
                                break
                    entry["before"] = target.text
                    target.text = str(edit.get("text", ""))
                    entry["after"] = target.text
                    entry["ok"] = True
            elif op == "replace_text":
                el = _find_text(root, edit.get("find"))
                if el is None:
                    entry["error"] = "text not found: {}".format(edit.get("find"))
                else:
                    entry["before"] = el.text
                    el.text = str(edit.get("replace", ""))
                    entry["after"] = el.text
                    entry["ok"] = True
            elif op == "translate":
                el = _find_by_id(root, edit.get("target"))
                if el is None:
                    entry["error"] = "target not found: {}".format(edit.get("target"))
                else:
                    dx = float(edit.get("dx", 0))
                    dy = float(edit.get("dy", 0))
                    if el.get("x") is not None and el.get("y") is not None:
                        entry["before"] = [el.get("x"), el.get("y")]
                        el.set("x", "%.2f" % (float(el.get("x")) + dx))
                        el.set("y", "%.2f" % (float(el.get("y")) + dy))
                        entry["after"] = [el.get("x"), el.get("y")]
                    else:
                        entry["before"] = el.get("transform")
                        el.set("transform", "translate(%.2f,%.2f)" % (dx, dy))
                        entry["after"] = el.get("transform")
                    entry["ok"] = True
            elif op == "remove":
                el = _find_by_id(root, edit.get("target"))
                if el is None:
                    entry["error"] = "target not found: {}".format(edit.get("target"))
                else:
                    parent = None
                    for p in root.iter():
                        if el in list(p):
                            parent = p
                            break
                    if parent is None:
                        entry["error"] = "target has no parent to remove from"
                    else:
                        entry["before"] = ET.tostring(el, encoding="unicode")[:200]
                        parent.remove(el)
                        entry["ok"] = True
            elif op == "insert_after":
                anchor = _find_by_id(root, edit.get("after"))
                if anchor is None:
                    entry["error"] = "anchor not found: {}".format(edit.get("after"))
                else:
                    frag = ET.fromstring(edit["xml"])
                    parent = None
                    for p in root.iter():
                        if anchor in list(p):
                            parent = p
                            break
                    if parent is None:
                        entry["error"] = "anchor has no parent"
                    else:
                        idx = list(parent).index(anchor)
                        parent.insert(idx + 1, frag)
                        entry["after"] = ET.tostring(frag, encoding="unicode")[:200]
                        entry["ok"] = True
            else:
                entry["error"] = "unknown op: {}".format(op)
        except Exception as exc:
            entry["error"] = str(exc)
        log.append(entry)
    return log


def main(argv):
    if len(argv) < 3:
        print("usage: python apply_edits.py INPUT.svg EDITS.json [OUT.svg]")
        return 2
    in_svg = argv[1]
    edits_path = argv[2]
    out_svg = argv[3] if len(argv) > 3 else os.path.splitext(in_svg)[0] + ".edited.svg"

    with open(edits_path, "r", encoding="utf-8-sig") as fh:
        edits_doc = json.load(fh)
    edits = edits_doc.get("edits", []) if isinstance(edits_doc, dict) else edits_doc

    tree = ET.parse(in_svg)
    root = tree.getroot()
    log = apply_edits(root, edits)

    body = ET.tostring(root, encoding="unicode")
    xml_decl = '<?xml version="1.0" encoding="UTF-8"?>\n'
    save_text(out_svg, xml_decl + body)

    report = {
        "input": in_svg,
        "output": out_svg,
        "edits": log,
        "applied": sum(1 for e in log if e.get("ok")),
        "failed": sum(1 for e in log if not e.get("ok")),
        "generated_at": now_iso(),
        "note": "SVG re-serialized with ElementTree: element structure, ids, "
                "layers and attributes preserved; comments/PIs/whitespace normalized.",
    }
    log_path = os.path.join(os.path.dirname(out_svg), "edit_log.json")
    save_json(log_path, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["failed"] == 0 else 5


if __name__ == "__main__":
    sys.exit(main(sys.argv))
