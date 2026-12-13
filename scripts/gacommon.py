#!/usr/bin/env python3
"""Shared stdlib-only helpers for the graphical-abstract skill.

The skill root is the parent directory of this ``scripts/`` directory, so the
package resolves its assets no matter where it is installed (e.g.
``/skills/weekly-skill`` at evaluation time, or a local working copy here).
Do not embed machine-specific paths in the spec or in generated files.
"""
import base64
import json
import os
import re
from datetime import datetime, timezone
from xml.sax.saxutils import escape

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Layer order used by the renderer. Each element in spec.json may override with
# its own "layer", but these are the canonical, self-explanatory layer names.
LAYER_ORDER = [
    "background",
    "panels",
    "images",
    "entities",
    "relations",
    "data",
    "labels",
    "legend",
    "scalebar",
    "annotations",
]


def resolve(path):
    """Resolve a path against the skill root; absolute paths pass through."""
    if not path:
        return path
    if os.path.isabs(path):
        return path
    return os.path.join(SKILL_ROOT, path)


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
    return path


def load_text(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return fh.read()


def save_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def xml_escape(value):
    return escape(str(value), {'"': "&quot;", "'": "&apos;"})


_ID_RE = re.compile(r"[^A-Za-z0-9_.-]")


def sanitize_id(value):
    s = _ID_RE.sub("_", str(value))
    if not s or s[0].isdigit():
        s = "e_" + s
    return s


_MIME = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
    "svg": "image/svg+xml", "gif": "image/gif", "webp": "image/webp",
    "tif": "image/tiff", "tiff": "image/tiff", "pdf": "application/pdf",
}


def image_to_data_uri(path):
    """Return a base64 ``data:`` URI for a local image file, else ``None``."""
    if not path or not os.path.isfile(path):
        return None
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    mime = _MIME.get(ext, "application/octet-stream")
    with open(path, "rb") as fh:
        data = base64.b64encode(fh.read()).decode("ascii")
    return "data:{};base64,{}".format(mime, data)


def resolve_href(href, base_dir):
    """Turn a local ``<image>`` href into a self-contained data URI.

    ``data:`` and ``http(s)://`` hrefs pass through unchanged. A relative path
    is resolved against ``base_dir`` (normally the SVG output directory).
    """
    if not href:
        return ""
    if href.startswith(("data:", "http://", "https://")):
        return href
    if href.startswith("file://"):
        href = href[len("file://"):]
    p = href if os.path.isabs(href) else os.path.join(base_dir, href)
    uri = image_to_data_uri(p)
    return uri or href


def attr_str(attrs):
    parts = []
    for key, value in attrs.items():
        if value is None or value is False:
            continue
        if value is True:
            parts.append(key)
        else:
            parts.append('{}="{}"'.format(key, xml_escape(value)))
    return " ".join(parts)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fail(message, code=2):
    sys_out(message)
    raise SystemExit(code)


def sys_out(message):
    print(message, flush=True)
