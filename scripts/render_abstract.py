#!/usr/bin/env python3
"""Render a graphical-abstract spec (spec.json) into a layered editable SVG.

Usage:
    python render_abstract.py SPEC_JSON [OUT_SVG]

Reads a declarative spec that maps claims to graphic elements, then emits a
self-contained SVG with named layers, stable element ids, and data-* attributes
that record claim/source/group/status for traceability. No external image files
are left dangling: local <image> hrefs are embedded as base64 data URIs.

The spec is the single source of truth for layout and encoding. See
../references/spec_schema.md for the full field reference.
"""
import math
import os
import sys

from gacommon import (
    LAYER_ORDER, attr_str, resolve_href, sanitize_id, save_text, xml_escape,
)

# Colorblind-safe accent for the one evidence-backed result highlighted on the
# page. Overridable via spec["highlight"].
HIGHLIGHT_COLOR = "#c1272d"


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _txt(v, default=""):
    if v is None:
        return default
    return str(v)


def _get(d, key, default=None):
    if isinstance(d, dict):
        return d.get(key, default)
    return default


def _element_bbox(elem):
    """Return (x, y, w, h) for an element, or None when unknown."""
    x = _num(_get(elem, "x"))
    y = _num(_get(elem, "y"))
    w = _num(_get(elem, "w"))
    h = _num(_get(elem, "h"))
    if w and h:
        return (x, y, w, h)
    cx = _get(elem, "cx")
    cy = _get(elem, "cy")
    r = _get(elem, "r")
    if cx is not None and cy is not None and r is not None:
        r = _num(r)
        return (_num(cx) - r, _num(cy) - r, 2 * r, 2 * r)
    if "x1" in elem and "x2" in elem:
        x1, y1 = _num(elem["x1"]), _num(elem["y1"])
        x2, y2 = _num(elem["x2"]), _num(elem["y2"])
        return (min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
    pts = _get(elem, "points")
    if isinstance(pts, list) and pts:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
    return None


def _center(elem):
    bbox = _element_bbox(elem)
    if bbox is None:
        return (None, None)
    x, y, w, h = bbox
    return (x + w / 2.0, y + h / 2.0)


def _arrow_head(x2, y2, angle, head_len, head_w, color):
    """Return SVG string for a filled triangular arrowhead at (x2, y2)."""
    bx = x2 - head_len * math.cos(angle)
    by = y2 - head_len * math.sin(angle)
    px = head_w * math.cos(angle + math.pi / 2)
    py = head_w * math.sin(angle + math.pi / 2)
    p1 = (x2, y2)
    p2 = (bx + px, by + py)
    p3 = (bx - px, by - py)
    pts = " ".join("{:.2f},{:.2f}".format(*p) for p in (p1, p2, p3))
    return ('<polygon points="{}" fill="{}" stroke="none"/>'
            .format(pts, color))


def _bar_head(x2, y2, angle, bar_w, color, stroke_width):
    """Return SVG string for a T/bar (inhibition) head at (x2, y2)."""
    px = bar_w * math.cos(angle + math.pi / 2)
    py = bar_w * math.sin(angle + math.pi / 2)
    p1 = (x2 + px, y2 + py)
    p2 = (x2 - px, y2 - py)
    return ('<line x1="{:.2f}" y1="{:.2f}" x2="{:.2f}" y2="{:.2f}" '
            'stroke="{}" stroke-width="{}" stroke-linecap="butt"/>'
            .format(p1[0], p1[1], p2[0], p2[1], color, stroke_width))


def _relation_svg(rel, index, elems_by_id):
    rel_id = sanitize_id(_get(rel, "id", "rel%d" % index))
    rtype = _get(rel, "type", "flow")
    stroke = _get(rel, "stroke", "#333333")
    sw = _num(_get(rel, "stroke_width", 2.4), 2.4)
    dash = _get(rel, "dash", None)
    status = _get(rel, "evidence_status", "schematic")
    pts = _get(rel, "points")

    # Default dash for non-causal relations; renderer must not draw a solid
    # causal arrowhead for correlation-only/association claims.
    if dash is None and rtype in ("association", "correlation"):
        dash = "6,5"
    if dash is None and status == "schematic":
        dash = "4,4"

    if isinstance(pts, list) and len(pts) >= 2:
        p0, p1 = pts[0], pts[-1]
    else:
        c0 = _center(elems_by_id.get(_get(rel, "from")))
        c1 = _center(elems_by_id.get(_get(rel, "to")))
        p0 = (c0[0], c0[1])
        p1 = (c1[0], c1[1])
        if p0[0] is None or p1[0] is None:
            p0, p1 = (0.0, 0.0), (10.0, 10.0)

    x1, y1 = _num(p0[0]), _num(p0[1])
    x2, y2 = _num(p1[0]), _num(p1[1])
    angle = math.atan2(y2 - y1, x2 - x1)
    head_len = max(11.0, sw * 4.5)
    head_w = head_len * 0.42

    parts = []
    line_attrs = {
        "x1": x1, "y1": y1, "x2": x2, "y2": y2,
        "stroke": stroke, "stroke-width": sw, "stroke-linecap": "round",
    }
    if dash:
        line_attrs["stroke-dasharray"] = dash
    parts.append("<line {} />".format(attr_str(line_attrs)))

    if rtype in ("activation", "causation", "flow", "conversion", "stimulates", "promotes"):
        parts.append(_arrow_head(x2, y2, angle, head_len, head_w, stroke))
    elif rtype in ("inhibition", "suppresses", "blocks"):
        parts.append(_bar_head(x2, y2, angle, head_w, stroke, sw))
    # association / correlation: no head, dashed line only.

    label = _get(rel, "label")
    label_attrs = _common_text(rel, default_size=26)
    if label:
        lx = (x1 + x2) / 2.0
        ly = (y1 + y2) / 2.0 - 8
        label_attrs.update({
            "x": lx, "y": ly, "text-anchor": "middle", "dominant-baseline": "bottom",
        })
        parts.append("<text {}>{}</text>".format(attr_str(label_attrs),
                                                 xml_escape(label)))

    data_attrs = {
        "id": rel_id,
        "data-relation": rtype,
        "data-status": status,
    }
    if _get(rel, "claim_ids"):
        data_attrs["data-claim"] = " ".join(map(str, rel["claim_ids"]))
    if _get(rel, "source"):
        data_attrs["data-source"] = _source_str(rel["source"])

    return "<g {}>{}</g>".format(attr_str(data_attrs), "".join(parts))


def _source_str(source):
    if isinstance(source, dict):
        ref = _get(source, "ref", "")
        loc = _get(source, "location", "")
        if ref and loc:
            return "{}:{}".format(ref, loc)
        return ref or loc
    return _txt(source)


def _common_text(elem, default_size=26):
    return {
        "font-family": _get(elem, "font_family"),
        "font-size": _num(_get(elem, "font_size", default_size), default_size),
        "font-weight": _get(elem, "font_weight", "normal"),
        "fill": _get(elem, "text_fill", _get(elem, "fill", "#1a1a1a")),
    }


def _element_svg(elem, base_dir):
    etype = _get(elem, "type", "rect")
    eid = sanitize_id(_get(elem, "id", "el"))
    status = _get(elem, "evidence_status", "data")
    fill = _get(elem, "fill", "#e0e0e0")
    stroke = _get(elem, "stroke", "#333333")
    sw = _num(_get(elem, "stroke_width", 1.5), 1.5)
    opacity = _num(_get(elem, "opacity", 1.0), 1.0)
    dash = _get(elem, "dash", None)

    # Visual convention: schematic -> dashed, missing -> dashed gray placeholder.
    if dash is None and status == "schematic":
        dash = "4,4"
    if dash is None and status == "missing":
        dash = "4,4"
    if status == "missing":
        fill = _get(elem, "fill", "#f5f5f5")
        stroke = _get(elem, "stroke", "#999999")
        opacity = min(opacity, 0.9)

    common = {"stroke": stroke, "stroke-width": sw, "opacity": opacity}
    if dash:
        common["stroke-dasharray"] = dash

    data_attrs = {}
    if _get(elem, "claim_ids"):
        data_attrs["data-claim"] = " ".join(map(str, elem["claim_ids"]))
    if _get(elem, "source"):
        data_attrs["data-source"] = _source_str(elem["source"])
    if _get(elem, "group"):
        data_attrs["data-group"] = str(elem["group"])
    data_attrs["data-status"] = status
    if _get(elem, "value") is not None:
        data_attrs["data-value"] = _get(elem, "value")
    if _get(elem, "unit"):
        data_attrs["data-unit"] = _get(elem, "unit")
    if _get(elem, "encoding"):
        data_attrs["data-encoding"] = _get(elem, "encoding")
    if _get(elem, "role"):
        data_attrs["data-role"] = _get(elem, "role")

    def elt(tag, attrs, inner=""):
        """A self-contained element carrying its stable id + data-* trace."""
        a = dict(attrs)
        a["id"] = eid
        a.update(data_attrs)
        if inner:
            return "<{} {}>{}</{}>".format(tag, attr_str(a), inner, tag)
        return "<{} {} />".format(tag, attr_str(a))

    if etype == "node":
        # Group keeps the user-facing id + data-*; rect and label get derived ids
        # so apply_edits can target the shape or the label deterministically.
        rx = _get(elem, "rx", 12)
        rect_attrs = dict(common, x=_get(elem, "x"), y=_get(elem, "y"),
                          width=_get(elem, "w"), height=_get(elem, "h"),
                          rx=rx, fill=fill, id=eid + "_rect")
        parts = ["<rect {} />".format(attr_str(rect_attrs))]
        text = _get(elem, "text")
        if text:
            text_attrs = _common_text(elem)
            text_attrs.update({
                "x": _num(_get(elem, "x")) + _num(_get(elem, "w")) / 2.0,
                "y": _num(_get(elem, "y")) + _num(_get(elem, "h")) / 2.0,
                "text-anchor": "middle",
                "dominant-baseline": "central",
                "id": eid + "_label",
            })
            parts.append("<text {}>{}</text>".format(attr_str(text_attrs),
                                                     xml_escape(text)))
        gattrs = dict(data_attrs, id=eid)
        return "<g {}>{}</g>".format(attr_str(gattrs), "".join(parts))

    if etype == "rect":
        return elt("rect", dict(common, x=_get(elem, "x"), y=_get(elem, "y"),
                                width=_get(elem, "w"), height=_get(elem, "h"),
                                rx=_get(elem, "rx", 0), fill=fill))
    if etype == "circle":
        return elt("circle", dict(common, cx=_get(elem, "cx"), cy=_get(elem, "cy"),
                                  r=_get(elem, "r"), fill=fill))
    if etype == "ellipse":
        return elt("ellipse", dict(common, cx=_get(elem, "cx"), cy=_get(elem, "cy"),
                                   rx=_get(elem, "rx"), ry=_get(elem, "ry"), fill=fill))
    if etype == "line":
        return elt("line", dict(common, x1=_get(elem, "x1"), y1=_get(elem, "y1"),
                                x2=_get(elem, "x2"), y2=_get(elem, "y2"), fill="none"))
    if etype in ("polyline", "polygon"):
        pts = _get(elem, "points", [])
        pts_str = " ".join("{:.2f},{:.2f}".format(_num(p[0]), _num(p[1]))
                           for p in pts)
        return elt(etype, dict(common, points=pts_str,
                               fill=(fill if etype == "polygon" else "none")))
    if etype == "path":
        return elt("path", dict(common, d=_get(elem, "d", ""),
                                fill=_get(elem, "path_fill", "none")))
    if etype == "image":
        href = resolve_href(_get(elem, "href", ""), base_dir)
        return elt("image", dict(common, x=_get(elem, "x"), y=_get(elem, "y"),
                                 width=_get(elem, "w"), height=_get(elem, "h"),
                                 href=href, preserveAspectRatio="xMidYMid meet"))
    if etype == "text":
        text_attrs = _common_text(elem)
        text_attrs.update({
            "x": _get(elem, "x"),
            "y": _get(elem, "y"),
            "text-anchor": _get(elem, "text_anchor", "start"),
            "dominant-baseline": _get(elem, "baseline", "auto"),
        })
        return elt("text", text_attrs, inner=xml_escape(_get(elem, "text", "")))
    if etype == "arrow":
        # Standalone arrow: id + data-* go on the shaft line; head is a sibling.
        x1, y1 = _num(_get(elem, "x1")), _num(_get(elem, "y1"))
        x2, y2 = _num(_get(elem, "x2")), _num(_get(elem, "y2"))
        angle = math.atan2(y2 - y1, x2 - x1)
        hl = max(11.0, sw * 4.5)
        hw = hl * 0.42
        a = dict(common, x1=x1, y1=y1, x2=x2, y2=y2)
        if dash:
            a["stroke-dasharray"] = dash
        parts = [elt("line", a)]
        rtype = _get(elem, "relation", "flow")
        if rtype in ("activation", "causation", "flow", "conversion"):
            parts.append(_arrow_head(x2, y2, angle, hl, hw, stroke))
        elif rtype in ("inhibition", "suppresses", "blocks"):
            parts.append(_bar_head(x2, y2, angle, hw, stroke, sw))
        return "".join(parts)
    return "<!-- unsupported element type: {} -->".format(xml_escape(etype))


def _auto_layout(panels, canvas, has_legend):
    """Assign x/y/w/h to panels that lack geometry, in reading order."""
    w = _num(canvas.get("width"), 1600)
    h = _num(canvas.get("height"), 1200)
    n = len(panels)
    margin = 60
    gap = 40
    top = 130
    bottom = 80 if has_legend else 50
    layout = _get(canvas, "layout", "row")
    if n == 0:
        return
    if layout == "grid" and n > 3:
        cols = 2
        rows = math.ceil(n / cols)
        cw = (w - 2 * margin - (cols - 1) * gap) / cols
        ch = (h - top - bottom - (rows - 1) * gap) / rows
        for i, p in enumerate(panels):
            if "x" in p and "w" in p:
                continue
            r, c = divmod(i, cols)
            p["x"] = margin + c * (cw + gap)
            p["y"] = top + r * (ch + gap)
            p["w"] = cw
            p["h"] = ch
    else:
        cw = (w - 2 * margin - (n - 1) * gap) / n
        ch = h - top - bottom
        for i, p in enumerate(panels):
            if "x" in p and "w" in p:
                continue
            p["x"] = margin + i * (cw + gap)
            p["y"] = top
            p["w"] = cw
            p["h"] = ch


def _panel_svg(panel, index):
    pid = sanitize_id(_get(panel, "id", "panel%d" % index))
    x = _num(_get(panel, "x"))
    y = _num(_get(panel, "y"))
    w = _num(_get(panel, "w"))
    hh = _num(_get(panel, "h"))
    fill = _get(panel, "fill", "#ffffff")
    stroke = _get(panel, "stroke", "#888888")
    sw = _num(_get(panel, "stroke_width", 1.6), 1.6)
    kind = _get(panel, "kind", "schematic")
    rect = ("<rect x=\"{}\" y=\"{}\" width=\"{}\" height=\"{}\" fill=\"{}\" "
            "stroke=\"{}\" stroke-width=\"{}\" rx=\"10\" />"
            .format(x, y, w, hh, fill, stroke, sw))
    label = _get(panel, "label", "")
    badge = _get(panel, "badge", index + 1)
    parts = [rect]
    if label:
        parts.append(
            '<text x="{}" y="{}" font-size="30" font-weight="bold" '
            'fill="#1a1a1a" text-anchor="start" dominant-baseline="auto">{}</text>'
            .format(x + 16, y - 16, xml_escape(label)))
    if badge is not None:
        parts.append(
            '<circle cx="{}" cy="{}" r="20" fill="#2c3e50"/>'
            '<text x="{}" y="{}" font-size="26" font-weight="bold" fill="#ffffff" '
            'text-anchor="middle" dominant-baseline="central">{}</text>'
            .format(x + 32, y + 28, x + 32, y + 28, xml_escape(badge)))
    title = _get(panel, "title")
    if title:
        parts.append(
            '<text x="{}" y="{}" font-size="28" font-weight="bold" fill="#1a1a1a" '
            'text-anchor="middle" dominant-baseline="auto">{}</text>'
            .format(x + w / 2.0, y + 32, xml_escape(title)))
    attrs = {"id": pid, "data-kind": kind}
    return "<g {}>{}</g>".format(attr_str(attrs), "".join(parts))


def _legend_svg(legend, index):
    lid = sanitize_id(_get(legend, "id", "legend%d" % index))
    parts = []
    g = _get(legend, "group", "?")
    label = _get(legend, "label", g)
    color = _get(legend, "color", "#888888")
    symbol = _get(legend, "symbol", "rect")
    swatch = ""
    if symbol == "circle":
        swatch = ('<circle cx="8" cy="8" r="7" fill="{}" stroke="#555555" '
                  'stroke-width="1"/>'.format(color))
    elif symbol == "line":
        swatch = ('<line x1="0" y1="8" x2="16" y2="8" stroke="{}" '
                  'stroke-width="3"/>'.format(color))
    else:
        swatch = ('<rect x="1" y="1" width="14" height="14" fill="{}" '
                  'stroke="#555555" stroke-width="1"/>'.format(color))
    parts.append(swatch)
    txt = label
    if _get(legend, "unit"):
        txt = "{} ({})".format(label, legend["unit"])
    if _get(legend, "n"):
        txt = "{} n={}".format(txt, legend["n"])
    parts.append('<text x="22" y="15" font-size="26" fill="#1a1a1a" '
                 'text-anchor="start" dominant-baseline="central">{}</text>'
                 .format(xml_escape(txt)))
    attrs = {"id": lid, "data-group": g}
    if _get(legend, "source"):
        attrs["data-source"] = _source_str(legend["source"])
    return "<g {}>{}</g>".format(attr_str(attrs), "".join(parts))


def _scalebar_svg(scalebar, index):
    sid = sanitize_id(_get(scalebar, "id", "scalebar"))
    x = _num(_get(scalebar, "x"))
    y = _num(_get(scalebar, "y"))
    px = _num(_get(scalebar, "pixel_length", 200), 200)
    length = _get(scalebar, "length")
    unit = _get(scalebar, "unit", "")
    label = _get(scalebar, "label") or ("{} {}".format(length, unit).strip())
    parts = [
        '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#1a1a1a" '
        'stroke-width="2.5" stroke-linecap="round"/>'.format(x, y, x + px, y),
        '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#1a1a1a" '
        'stroke-width="2.5"/>'.format(x, y - 8, x, y + 8),
        '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#1a1a1a" '
        'stroke-width="2.5"/>'.format(x + px, y - 8, x + px, y + 8),
        '<text x="{}" y="{}" font-size="26" fill="#1a1a1a" '
        'text-anchor="middle" dominant-baseline="auto">{}</text>'
        .format(x + px / 2.0, y - 16, xml_escape(label)),
    ]
    attrs = {"id": sid, "data-length": length, "data-unit": unit}
    if _get(scalebar, "source"):
        attrs["data-source"] = _source_str(scalebar["source"])
    return "<g {}>{}</g>".format(attr_str(attrs), "".join(parts))


def _highlight_svg(spec, elems_by_id):
    hl = _get(spec, "highlight")
    if not hl:
        return "", None
    claim_id = _get(hl, "claim_id")
    label = _get(hl, "label", "核心结果（有证据）")
    color = _get(hl, "color", HIGHLIGHT_COLOR)
    # Highlight the data-backed encodings of the key claim (not schematic nodes
    # that merely reference the same claim in another panel).
    boxes = []
    for el in spec.get("elements", []):
        if claim_id in (_get(el, "claim_ids") or []) and \
                _get(el, "evidence_status", "data") == "data":
            b = _element_bbox(el)
            if b:
                boxes.append(b)
    if not boxes:
        for el in spec.get("elements", []):
            if claim_id in (_get(el, "claim_ids") or []):
                b = _element_bbox(el)
                if b:
                    boxes.append(b)
    if not boxes:
        return "", claim_id
    x = min(b[0] for b in boxes)
    y = min(b[1] for b in boxes)
    x2 = max(b[0] + b[2] for b in boxes)
    y2 = max(b[1] + b[3] for b in boxes)
    pad = 14
    parts = [
        '<rect x="{}" y="{}" width="{}" height="{}" fill="none" stroke="{}" '
        'stroke-width="4" stroke-dasharray="10,6" rx="10"/>'
        .format(x - pad, y - pad, x2 - x + 2 * pad, y2 - y + 2 * pad, color),
        '<text x="{}" y="{}" font-size="26" font-weight="bold" fill="{}" '
        'text-anchor="start" dominant-baseline="auto">{}</text>'
        .format(x - pad, y - pad - 10, color, xml_escape(label)),
    ]
    return '<g id="highlight" data-claim="{}">{}</g>'.format(claim_id,
                                                              "".join(parts)), claim_id


def _status_note_svg(spec):
    statuses = set()
    for el in spec.get("elements", []):
        statuses.add(_get(el, "evidence_status", "data"))
    for r in spec.get("relations", []):
        statuses.add(_get(r, "evidence_status", "schematic"))
    if "missing" in statuses or "schematic" in statuses:
        w = _num(spec.get("canvas", {}).get("width"), 1600)
        h = _num(spec.get("canvas", {}).get("height"), 1200)
        text = "图例：实线/实底 = 有数据支撑；虚线 = 示意；灰色虚线框 = 证据缺失"
        return ('<text x="{}" y="{}" font-size="26" fill="#666666" '
                'text-anchor="middle" dominant-baseline="auto">{}</text>'
                .format(w / 2.0, h - 20, xml_escape(text)))
    return ""


def render_spec(spec, base_dir):
    canvas = spec.get("canvas", {})
    width = _num(canvas.get("width"), 1600)
    height = _num(canvas.get("height"), 1200)
    background = _get(canvas, "background", "#ffffff")
    font_family = _get(canvas, "font_family",
                       "DejaVu Sans, Arial, 'Noto Sans CJK SC', 'WenQuanYi Micro Hei', sans-serif")
    meta = spec.get("meta", {})

    panels = list(spec.get("panels", []))
    _auto_layout(panels, canvas, bool(spec.get("legend")))

    # Set default font family on elements that do not override it.
    for el in spec.get("elements", []):
        if "font_family" not in el:
            el["font_family"] = font_family
    for r in spec.get("relations", []):
        if "font_family" not in r:
            r["font_family"] = font_family

    elems_by_id = {_get(e, "id"): e for e in spec.get("elements", [])}

    layers = {}
    for ln in LAYER_ORDER:
        layers[ln] = []

    # background
    layers["background"].append(
        '<rect x="0" y="0" width="{}" height="{}" fill="{}"/>'
        .format(width, height, background))

    # title
    title = _get(meta, "title")
    if title:
        layers["labels"].append(
            '<text x="{}" y="70" font-size="34" font-weight="bold" fill="#1a1a1a" '
            'text-anchor="middle" dominant-baseline="auto">{}</text>'
            .format(width / 2.0, xml_escape(title)))

    # panels
    for i, p in enumerate(panels):
        layers["panels"].append(_panel_svg(p, i))

    # elements into their layer
    for i, el in enumerate(spec.get("elements", [])):
        ln = _get(el, "layer", "entities")
        if ln not in layers:
            ln = "entities"
        layers[ln].append(_element_svg(el, base_dir))

    # relations
    for i, r in enumerate(spec.get("relations", [])):
        layers["relations"].append(_relation_svg(r, i, elems_by_id))

    # legend
    legend_x = _get(spec.get("legend_layout", {}), "x")
    legend_y = _get(spec.get("legend_layout", {}), "y")
    if legend_x is None:
        legend_x = 70
    if legend_y is None:
        legend_y = height - 70
    step = _num(_get(spec.get("legend_layout", {}), "step", 30), 30)
    for i, lg in enumerate(spec.get("legend", [])):
        lg = dict(lg)
        lg.setdefault("x", legend_x)
        lg.setdefault("y", legend_y + i * step)
        layers["legend"].append(_legend_svg(lg, i))

    # scalebar
    if spec.get("scalebar"):
        layers["scalebar"].append(_scalebar_svg(spec["scalebar"], 0))

    # highlight + status note
    hl_svg, _ = _highlight_svg(spec, elems_by_id)
    if hl_svg:
        layers["annotations"].append(hl_svg)
    note = _status_note_svg(spec)
    if note:
        layers["annotations"].append(note)

    # assemble
    svg_parts = []
    svg_parts.append(
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" '
        'width="{}" height="{}" viewBox="0 0 {} {}" '
        'font-family="{}" xml:lang="zh-CN">'
        .format(width, height, width, height, xml_escape(font_family)))
    svg_parts.append(
        '<desc>{}</desc>'.format(xml_escape(_get(meta, "description",
                                                 "Graphical abstract"))))
    for ln in LAYER_ORDER:
        if not layers[ln]:
            continue
        svg_parts.append('<g id="layer-{}" data-layer="{}">'
                         .format(ln, ln))
        svg_parts.extend(layers[ln])
        svg_parts.append('</g>')
    svg_parts.append('</svg>')
    return "\n".join(svg_parts)


def main(argv):
    if len(argv) < 2:
        print("usage: python render_abstract.py SPEC_JSON [OUT_SVG]")
        return 2
    spec_path = argv[1]
    out_svg = argv[2] if len(argv) > 2 else os.path.splitext(spec_path)[0] + ".svg"
    import json
    with open(spec_path, "r", encoding="utf-8-sig") as fh:
        spec = json.load(fh)
    base_dir = os.path.dirname(os.path.abspath(spec_path))
    svg = render_spec(spec, base_dir)
    save_text(out_svg, svg)
    print("wrote {} ({} bytes)".format(out_svg, len(svg)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
