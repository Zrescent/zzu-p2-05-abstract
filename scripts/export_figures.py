#!/usr/bin/env python3
"""Export a rendered SVG to a real PNG and PDF, with graceful fallback.

Usage:
    python export_figures.py INPUT.svg [SPEC.json] [OUT.png] [OUT.pdf] [DPI]

Physical size is taken from ``spec.canvas.physical`` (inches) when present,
otherwise derived from the SVG width/height and the requested DPI. The script
tries available renderers in order and writes ``export_log.json`` next to the
PNG recording which backend succeeded (or why every backend failed).
"""
import json
import os
import shutil
import subprocess
import sys

from gacommon import now_iso, save_json


def _physical_size(spec, width_px, height_px, dpi):
    phys = None
    if spec:
        phys = spec.get("canvas", {}).get("physical")
    if isinstance(phys, dict) and phys.get("width_in") and phys.get("height_in"):
        return float(phys["width_in"]), float(phys["height_in"])
    return width_px / float(dpi), height_px / float(dpi)


def _run(cmd):
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return proc.returncode, proc.stderr
    except FileNotFoundError:
        return None, "not found"
    except Exception as exc:  # pragma: no cover - defensive
        return None, str(exc)


def _try_cairosvg(svg_text, out_png, out_pdf, w_px, h_px, w_pt, h_pt):
    try:
        import cairosvg  # noqa: F401
    except ImportError:
        return False, "cairosvg not installed"
    errs = []
    try:
        if out_png:
            cairosvg.svg2png(bytestring=svg_text.encode("utf-8"), write_to=out_png,
                             output_width=int(round(w_px)),
                             output_height=int(round(h_px)),
                             background_color="white")
    except Exception as exc:
        errs.append("png: {}".format(exc))
    try:
        if out_pdf:
            cairosvg.svg2pdf(bytestring=svg_text.encode("utf-8"), write_to=out_pdf,
                             output_width=w_pt, output_height=h_pt)
    except Exception as exc:
        errs.append("pdf: {}".format(exc))
    return (not errs), "; ".join(errs) if errs else "cairosvg ok"


def _try_binary(svg_path, out_png, out_pdf, w_px, h_px):
    for binary in ("rsvg-convert", "inkscape"):
        if shutil.which(binary) is None:
            continue
        errs = []
        try:
            if out_png:
                if binary == "rsvg-convert":
                    rc, err = _run([binary, "-w", str(int(round(w_px))),
                                    "-h", str(int(round(h_px))),
                                    "-o", out_png, svg_path])
                else:
                    rc, err = _run([binary, svg_path, "--export-filename=" + out_png,
                                    "--export-width=" + str(int(round(w_px))),
                                    "--export-height=" + str(int(round(h_px)))])
                if rc != 0:
                    errs.append("png: {}".format(err))
            if out_pdf:
                if binary == "rsvg-convert":
                    rc, err = _run([binary, "-f", "pdf", "-o", out_pdf, svg_path])
                else:
                    rc, err = _run([binary, svg_path, "--export-filename=" + out_pdf,
                                    "--export-type=pdf"])
                if rc != 0:
                    errs.append("pdf: {}".format(err))
        except Exception as exc:
            errs.append(str(exc))
        if not errs and (not out_png or os.path.isfile(out_png)) and \
                (not out_pdf or os.path.isfile(out_pdf)):
            return True, "{} ok".format(binary)
    return False, "no rsvg-convert/inkscape succeeded"


def _try_svglib(svg_path, out_png, out_pdf):
    try:
        from svglib.svglib import svg2rlg
        from reportlab.graphics import renderPDF, renderPM
    except ImportError:
        return False, "svglib/reportlab not installed"
    try:
        drawing = svg2rlg(svg_path)
        if drawing is None:
            return False, "svg2rlg returned None"
        if out_pdf:
            renderPDF.drawToFile(drawing, out_pdf)
        if out_png:
            renderPM.drawToFile(drawing, out_png, fmt="PNG")
        return True, "svglib+reportlab ok"
    except Exception as exc:
        return False, "svglib: {}".format(exc)


def _pdf_to_png(out_pdf, out_png, dpi):
    for binary in ("pdftoppm",):
        if shutil.which(binary) is None:
            return False
        try:
            rc, err = _run([binary, "-png", "-r", str(int(dpi)), "-singlefile",
                            out_pdf, os.path.splitext(out_png)[0]])
            return rc == 0 and os.path.isfile(out_png)
        except Exception:
            return False
    return False


def main(argv):
    if len(argv) < 2:
        print("usage: python export_figures.py INPUT.svg [SPEC.json] [OUT.png] [OUT.pdf] [DPI]")
        return 2
    svg_path = argv[1]
    spec_path = argv[2] if len(argv) > 2 and argv[2].endswith(".json") else None
    rest = argv[2 + (1 if spec_path else 0):]
    out_png = rest[0] if len(rest) > 0 else os.path.splitext(svg_path)[0] + ".png"
    out_pdf = rest[1] if len(rest) > 1 else os.path.splitext(svg_path)[0] + ".pdf"
    dpi = int(rest[2]) if len(rest) > 2 else 300

    spec = None
    if spec_path and os.path.isfile(spec_path):
        with open(spec_path, "r", encoding="utf-8-sig") as fh:
            spec = json.load(fh)

    # Read width/height from the SVG root.
    with open(svg_path, "r", encoding="utf-8-sig") as fh:
        svg_text = fh.read()
    import re
    m = re.search(r'<svg[^>]*\swidth="([\d.]+)"[^>]*\sheight="([\d.]+)"', svg_text)
    if not m:
        m = re.search(r'<svg[^>]*\bviewBox="0 0 ([\d.]+) ([\d.]+)"', svg_text)
    if m:
        width_px = float(m.group(1))
        height_px = float(m.group(2))
    else:
        width_px, height_px = 1600.0, 1200.0

    w_in, h_in = _physical_size(spec, width_px, height_px, dpi)
    w_px = w_in * dpi
    h_px = h_in * dpi
    w_pt = w_in * 72.0
    h_pt = h_in * 72.0

    result = {
        "input": svg_path,
        "dpi": dpi,
        "physical_size_in": [round(w_in, 4), round(h_in, 4)],
        "png_px": [int(round(w_px)), int(round(h_px))],
        "pdf_pt": [round(w_pt, 2), round(h_pt, 2)],
        "backend": None,
        "png": None,
        "pdf": None,
        "errors": [],
        "generated_at": now_iso(),
    }

    attempts = [
        ("cairosvg", lambda: _try_cairosvg(svg_text, out_png, out_pdf,
                                           w_px, h_px, w_pt, h_pt)),
        ("binary", lambda: _try_binary(svg_path, out_png, out_pdf, w_px, h_px)),
        ("svglib", lambda: _try_svglib(svg_path, out_png, out_pdf)),
    ]
    ok = False
    for name, fn in attempts:
        ok, msg = fn()
        if ok:
            result["backend"] = name
            break
        result["errors"].append("{}: {}".format(name, msg))

    # If PDF exists but PNG does not, try pdftoppm as a last resort.
    if out_png and not os.path.isfile(out_png) and os.path.isfile(out_pdf):
        if _pdf_to_png(out_pdf, out_png, dpi):
            result["backend"] = (result["backend"] or "") + "+pdftoppm"
            ok = True

    result["png"] = out_png if os.path.isfile(out_png) else None
    result["pdf"] = out_pdf if os.path.isfile(out_pdf) else None
    result["success"] = bool(result["png"] or result["pdf"])
    if not result["success"]:
        result["errors"].append("no renderer available; SVG delivered only")

    log_path = os.path.join(os.path.dirname(out_png or out_pdf),
                            "export_log.json")
    save_json(log_path, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["success"] else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv))
