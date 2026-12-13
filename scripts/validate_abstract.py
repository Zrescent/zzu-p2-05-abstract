#!/usr/bin/env python3
"""Validate a rendered graphical abstract against its spec and claims.

Usage:
    python validate_abstract.py SPEC_JSON [SVG] [CLAIMS.json] [WORK_DIR]

Produces ``check_report.json`` in WORK_DIR (default: spec directory) and, when
a PNG/SVG renderer is available, a down-scaled ``thumbnail.png``. Checks are
deterministic and independent of any LLM; they cover canvas bounds, panel
containment, overlap, minimum font size at target size, legend <-> group
consistency, relation direction vs. causation, unit presence, scale bar,
non-ASCII text, and the bidirectional claim <-> element mapping.
"""
import json
import math
import os
import re
import sys

from gacommon import load_json, now_iso, save_json
from render_abstract import _element_bbox

MIN_FONT_PT_ERROR = 6.0
MIN_FONT_PT_WARN = 7.0


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _get(d, k, default=None):
    return d.get(k, default) if isinstance(d, dict) else default


def _bbox_intersection(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x0, y0 = max(ax, bx), max(ay, by)
    x1, y1 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return (x1 - x0) * (y1 - y0)


def _has_dash(elem_or_rel):
    return bool(_get(elem_or_rel, "dash"))


def main(argv):
    if len(argv) < 2:
        print("usage: python validate_abstract.py SPEC_JSON [SVG] [CLAIMS.json] [WORK_DIR]")
        return 2
    spec_path = argv[1]
    svg_path = argv[2] if len(argv) > 2 else os.path.splitext(spec_path)[0] + ".svg"
    claims_path = argv[3] if len(argv) > 3 else None
    work_dir = argv[4] if len(argv) > 4 else os.path.dirname(os.path.abspath(spec_path))

    spec = load_json(spec_path)
    claims = load_json(claims_path) if claims_path and os.path.isfile(claims_path) else None
    canvas = spec.get("canvas", {})
    width = _num(canvas.get("width"), 1600)
    height = _num(canvas.get("height"), 1200)
    dpi = _num(canvas.get("dpi"), 300)
    phys = canvas.get("physical")
    if isinstance(phys, dict) and phys.get("width_in"):
        w_in = _num(phys["width_in"])
    else:
        w_in = width / dpi
    # SVG user unit -> inches -> points.
    unit_to_pt = (w_in / width) * 72.0

    errors, warnings, info = [], [], []

    # 1. canvas bounds + panel containment.
    panels = [p for p in spec.get("panels", []) if _get(p, "w")]
    elements = spec.get("elements", [])
    for el in elements:
        b = _element_bbox(el)
        if b is None:
            continue
        x, y, w, h = b
        if x < -2 or y < -2 or x + w > width + 2 or y + h > height + 2:
            errors.append("element {} bbox outside canvas: {}".format(
                _get(el, "id", "?"), [round(v, 1) for v in b]))
        if panels:
            cx, cy = x + w / 2.0, y + h / 2.0
            inside = any(px <= cx <= px + pw and py <= cy <= py + ph
                         for px, py, pw, ph in
                         [(_num(p["x"]), _num(p["y"]), _num(p["w"]), _num(p["h"]))
                          for p in panels])
            if not inside and _get(el, "role") not in ("annotation", "background"):
                warnings.append("element {} center outside any panel".format(
                    _get(el, "id", "?")))

    # 2. overlap between solid shape elements (not text/images).
    shape_types = {"rect", "circle", "ellipse", "node", "polygon"}
    shapes = [e for e in elements if _get(e, "type") in shape_types]
    overlaps = 0
    for i in range(len(shapes)):
        for j in range(i + 1, len(shapes)):
            a = _element_bbox(shapes[i])
            b = _element_bbox(shapes[j])
            if not a or not b:
                continue
            inter = _bbox_intersection(a, b)
            smaller = min(a[2] * a[3], b[2] * b[3])
            if smaller > 0 and inter / smaller > 0.30:
                overlaps += 1
                warnings.append("overlap: {} vs {} ({:.0%} of smaller)".format(
                    _get(shapes[i], "id", "?"), _get(shapes[j], "id", "?"),
                    inter / smaller))
    info.append("overlapping solid shapes above threshold: {}".format(overlaps))

    # 3. font size at target size (parse SVG text elements for actual sizes).
    svg_text = ""
    if os.path.isfile(svg_path):
        with open(svg_path, "r", encoding="utf-8-sig") as fh:
            svg_text = fh.read()
    font_sizes = [float(m) for m in re.findall(r'font-size="([\d.]+)"', svg_text)]
    small = []
    for fs in font_sizes:
        pt = fs * unit_to_pt
        if pt < MIN_FONT_PT_ERROR:
            small.append(round(pt, 1))
    if small:
        errors.append("{} text element(s) below {} pt at target size (min {})".format(
            len(small), MIN_FONT_PT_ERROR, min(small)))
    elif font_sizes:
        min_pt = min(fs * unit_to_pt for fs in font_sizes)
        info.append("min rendered font size at target: {:.1f} pt".format(min_pt))
        if min_pt < MIN_FONT_PT_WARN:
            warnings.append("min font {:.1f} pt is below {:.1f} pt recommendation".format(
                min_pt, MIN_FONT_PT_WARN))

    # 4. legend <-> group consistency.
    legend = spec.get("legend", [])
    legend_groups = set(_get(lg, "group") for lg in legend if _get(lg, "group"))
    data_groups = set(_get(e, "group") for e in elements if _get(e, "group"))
    missing_legend = sorted(g for g in data_groups if g not in legend_groups)
    unused_legend = sorted(g for g in legend_groups if g not in data_groups)
    if missing_legend:
        errors.append("data groups without legend entry: {}".format(missing_legend))
    if unused_legend:
        warnings.append("legend entries not used by any data element: {}".format(unused_legend))

    # 5. correlation vs. causation direction.
    claim_strength = {}
    if claims:
        claim_strength = {c.get("id"): c.get("strength") for c in claims if isinstance(c, dict)}
    for rel in spec.get("relations", []):
        rtype = _get(rel, "type", "flow")
        for cid in (_get(rel, "claim_ids") or []):
            strength = claim_strength.get(cid)
            if strength in ("correlation_only", "association") and rtype in (
                    "activation", "causation", "inhibition", "leads_to", "promotes"):
                errors.append("claim {} is {} but relation {} is drawn as {} (causation)".format(
                    cid, strength, _get(rel, "id", "?"), rtype))
        if rtype in ("association", "correlation") and not _has_dash(rel):
            warnings.append("relation {} is association but has no dash".format(
                _get(rel, "id", "?")))

    # 6. unit presence on data-encoded elements.
    for el in elements:
        if _get(el, "value") is not None and not _get(el, "unit"):
            warnings.append("element {} has value but no unit".format(_get(el, "id", "?")))
        if _get(el, "encoding") and not _get(el, "group"):
            warnings.append("element {} has encoding but no group".format(
                _get(el, "id", "?")))

    # 7. scale bar.
    has_image = any(_get(e, "type") == "image" for e in elements)
    if has_image and not spec.get("scalebar"):
        warnings.append("image element present but no scale bar in spec")
    if _get(spec.get("meta", {}), "requires_scalebar") and not spec.get("scalebar"):
        errors.append("meta.requires_scalebar is true but no scalebar in spec")

    # 8. non-ASCII text (CJK font dependency).
    non_ascii = re.findall(r'>([^<]*[^\x00-\x7f][^<]*)<', svg_text)
    if non_ascii:
        info.append("non-ASCII text present ({} spans); verify a CJK-capable "
                    "font is installed for export".format(len(non_ascii)))

    # 9. claim <-> element bidirectional mapping.
    if claims:
        claim_ids = {c.get("id") for c in claims}
        used = set()
        for el in elements:
            used.update(_get(el, "claim_ids") or [])
        for rel in spec.get("relations", []):
            used.update(_get(rel, "claim_ids") or [])
        orphan_claims = sorted(claim_ids - used)
        if orphan_claims:
            warnings.append("claims not mapped to any element: {}".format(orphan_claims))
        for el in elements:
            if not (_get(el, "claim_ids") or _get(el, "role") in
                    ("annotation", "background", "label", "panel")):
                warnings.append("element {} has no claim id".format(_get(el, "id", "?")))
        info.append("claims={} mapped={}".format(len(claim_ids), len(claim_ids) - len(orphan_claims)))

    # 10. evidence status coverage.
    status_counts = {}
    for el in elements:
        s = _get(el, "evidence_status", "data")
        status_counts[s] = status_counts.get(s, 0) + 1
    info.append("element evidence status: {}".format(status_counts))

    # Thumbnail (best effort, does not fail validation if unavailable).
    thumb_path = os.path.join(work_dir, "thumbnail.png")
    try:
        import cairosvg
        thumb_w = min(600, int(width))
        thumb_h = int(round(height * thumb_w / width)) if width else 600
        cairosvg.svg2png(url=svg_path if os.path.isfile(svg_path) else None,
                         bytestring=(svg_text.encode("utf-8") if not os.path.isfile(svg_path)
                                     else None),
                         write_to=thumb_path, output_width=thumb_w,
                         output_height=thumb_h, background_color="white")
        info.append("thumbnail generated {}x{}".format(thumb_w, thumb_h))
    except Exception as exc:
        warnings.append("thumbnail not generated: {}".format(exc))

    report = {
        "spec": os.path.basename(spec_path),
        "svg": os.path.basename(svg_path) if os.path.isfile(svg_path) else None,
        "canvas": [width, height],
        "dpi": dpi,
        "physical_width_in": round(w_in, 4),
        "unit_to_pt": round(unit_to_pt, 4),
        "thumbnail": os.path.basename(thumb_path) if os.path.isfile(thumb_path) else None,
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "passed": len(errors) == 0,
        "generated_at": now_iso(),
    }
    out = os.path.join(work_dir, "check_report.json")
    save_json(out, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 4


if __name__ == "__main__":
    sys.exit(main(sys.argv))
