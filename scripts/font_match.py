#!/usr/bin/env python3
"""Shortlist local typefaces, or audit paired editppt fonts. Never install fonts."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import zlib

from PIL import ImageFont

from preflight import inventory_fonts

ROOT = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def digest(path):
    with path.open("rb") as stream:
        result = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def catalog():
    return json.loads((ROOT / "index.json").read_text(encoding="utf-8"))["fonts"]


def verify(row):
    for field in ("file", "license"):
        path = ROOT / row[field]
        key = "sha256" if field == "file" else "license_sha256"
        if digest(path) != row[key]:
            raise ValueError(f"asset hash mismatch: {path}")


def detected(row, inventory):
    # A similar filename/family, another version or the bundled file is not proof.
    source = ROOT / row["file"]
    for item in inventory:
        path = Path(item["path"])
        if (item["family"].casefold() != row["family"].casefold()
                and path.name.casefold() != source.name.casefold()):
            continue
        try:
            if path.resolve() != source and digest(path) == row["sha256"]:
                return str(path)
        except OSError:
            continue
    return None


def missing(row, text):
    # SHA-bound coverage bitmap: no fontTools, network, or platform font APIs needed.
    bits = zlib.decompress(base64.b64decode(row["cmap"]))
    def has(c):
        i, j = divmod(ord(c), 8)
        return i < len(bits) and bits[i] & (1 << j)
    return "".join(c for c in dict.fromkeys(text) if c not in "\n\r" and not has(c))


def measure(row, text, size):
    font = ImageFont.truetype(str(ROOT / row["file"]), size)
    def width(line):
        left, _, right, _ = font.getbbox(line)
        return max(font.getlength(line), right) - min(0, left)
    return math.ceil(max(map(width, text.splitlines()), default=0))


def match(rows, inventory, text, size, width=None, style=None, installed_only=False):
    options, rejected = [], []
    for row in rows:
        verify(row)
        path = detected(row, inventory)
        absent = missing(row, text)
        pixels = None if absent else measure(row, text, size)
        reasons = []
        if absent:
            reasons.append("missing-glyphs")
        if pixels is not None and width is not None and pixels > width:
            reasons.append("too-wide")
        if installed_only and not path:
            reasons.append("not-detected")
        info = dict(family=row["family"], style=row["style"], usage=row["usage"],
                    missing=absent, width_px=pixels, detected_copy=path)
        if reasons:
            rejected.append(dict(info, reasons=reasons))
            continue
        pair = dict(font=row["family"], preview_font=str(ROOT / row["file"]))
        options.append(dict(info, editppt=pair, sha256=row["sha256"],
                            license=str(ROOT / row["license"])))
    options.sort(key=lambda opt: (bool(style and opt["style"] != style),
                                  not opt["detected_copy"],
                                  width - opt["width_px"] if width else 0))
    return {"size_px": size, "options": options, "rejected": rejected}


def runs(box):
    if box.get("paragraphs"):
        for p in box["paragraphs"]:
            if isinstance(p, str):
                yield {"text": p}
            else:
                yield from p.get("runs", [{"text": p.get("text", "")}])
    else:
        yield from box.get("runs") or [{"text": box.get("text", "")}]


def audit(manifest, rows, inventory, installed_only=False):
    """Match editppt's effective OOXML and preview inheritance, not just the box."""
    families = {row["family"].casefold(): row for row in rows}
    files = {Path(row["file"]).name.casefold(): row for row in rows}
    checked, errors, skipped = {}, [], 0
    boxes = manifest["text_boxes"]
    if not isinstance(boxes, list):
        raise ValueError("expected a text_boxes array")
    for i, box in enumerate(boxes):
        for j, run in enumerate(runs(box)):
            name = run.get("font", box.get("font", ""))
            # The companion preview flattens paragraphs and uses the box font.
            preview = box.get("preview_font")
            if not box.get("paragraphs"):
                preview = run.get("preview_font") or preview
            path = Path(preview or "")
            row = families.get(name.casefold())
            face = files.get(path.name.casefold())
            if not row and not face:
                skipped += 1
                continue
            where = f"text_boxes[{i}] run {j}"
            if (not row or row != face or not path.is_absolute()
                    or path.resolve() != ROOT / row["file"]):
                errors.append(f"{where}: font and bundled preview_font disagree")
                continue
            if name not in checked:
                verify(row)
                checked[name] = detected(row, inventory)
                if installed_only and not checked[name]:
                    errors.append(f"{name}: exact installed copy not detected")
            absent = missing(row, run.get("text", ""))
            if absent:
                errors.append(f"{where}: missing glyphs {absent}")
            if box.get("paragraphs") and (box.get("runs") or any(
                    isinstance(p, dict) and p.get("text") and not p.get("runs")
                    for p in box["paragraphs"])):
                errors.append(f"{where}: use unambiguous paragraphs with runs or plain strings")
    if not checked and not errors:
        errors.append("no bundled typeface checked")
    return {"detected_copies": checked, "unassessed_external_runs": skipped, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--text")
    mode.add_argument("--text-file", type=Path)
    mode.add_argument("--manifest", type=Path, help="audit an editppt page, not slide-manifest.json")
    parser.add_argument("--style", choices=("hand", "brush", "playful", "display", "latin"),
                        help="preferred style, not a forced substitution")
    parser.add_argument("--family", help="exact bundled family")
    parser.add_argument("--size-px", type=int)
    parser.add_argument("--width-px", type=int, help="usable line width at the same pixel scale")
    parser.add_argument("--installed-only", action="store_true")
    args = parser.parse_args()
    rows = catalog()
    inventory, methods = inventory_fonts(8)
    if args.manifest:
        if args.style or args.family or args.size_px is not None or args.width_px is not None:
            parser.error("style, family and geometry apply only to text matching")
        report = audit(json.loads(args.manifest.read_text(encoding="utf-8")),
                       rows, inventory, args.installed_only)
        ok = not report["errors"]
    else:
        text = args.text_file.read_text(encoding="utf-8") if args.text_file else args.text
        if not text.strip() or (args.size_px is not None and not 1 <= args.size_px <= 4096):
            parser.error("supply non-empty text and a size in 1..4096 px")
        if args.width_px is not None and (not args.size_px or args.width_px < 1):
            parser.error("--width-px requires a positive width and explicit --size-px")
        if args.family:
            rows = [r for r in rows if r["family"].casefold() == args.family.casefold()]
            if not rows:
                parser.error("unknown bundled font family")
        report = match(rows, inventory, text, args.size_px or 48, args.width_px,
                       args.style, args.installed_only)
        ok = bool(report["options"])
    report["inventory_methods"] = methods
    report["office_render_verified"] = False
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError, AttributeError, zlib.error) as exc:
        raise SystemExit(f"font audit failed: {exc}") from exc
