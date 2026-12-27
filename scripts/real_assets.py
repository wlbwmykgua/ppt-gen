"""Local source gallery and original-pixel placement. No search, uploads or approval decisions."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from html import escape
import io
import json
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from local_runtime import sha256


def sources(slide, *, candidates=False, size_only=False):
    items = slide.get("real_assets", [])
    if not isinstance(items, list):
        raise ValueError("real_assets must be an array")
    seen = set()
    for item in items:
        required = ("id", "path", "sha256", "source", "credit", "date", "usage", "purpose")
        if not isinstance(item, dict) or not all(
                isinstance(item.get(k), str) and item[k].strip() for k in required):
            raise ValueError("real asset requires " + ", ".join(required))
        key = item["id"]
        if key in seen or item.get("kind") not in ("evidence", "scene"):
            raise ValueError(f"{key}: duplicate ID or unknown asset kind")
        seen.add(key)
        if not candidates and item.get("approved") is not True:
            raise ValueError(f"{key}: unapproved original; resolve selection and usage first")
        path = Path(item["path"])
        if not path.is_absolute() or not path.is_file() or sha256(path) != item["sha256"]:
            raise ValueError(f"{key}: original is missing or changed")
        with Image.open(path) as im:
            if im.format not in ("PNG", "JPEG") or getattr(im, "is_animated", False):
                raise ValueError(f"{key}: use a still PNG or JPEG")
            if size_only:
                w, h = im.size
                yield item, ((h, w) if im.getexif().get(274) in (5, 6, 7, 8) else (w, h))
            else:
                yield item, ImageOps.exif_transpose(im).convert("RGBA")


def cue(slide):
    """Only public geometry, never filenames, metadata or source material."""
    aspects = Counter("横" if w > h * 1.1 else "竖" if h > w * 1.1 else "方"
                      for _, (w, h) in sources(slide, size_only=True))
    return "、".join(f"{n}张{kind}图" for kind, n in aspects.items())


def prompt(slide):
    slots = cue(slide)
    return f"为{slots}留白，不画替代图或占位文字。" if slots else ""


def board_prompt(deck, spec):
    hints = [f'第{s["page"]}页{slots}' for s in deck["slides"]
             if s["id"] in spec["page_ids"] and (slots := cue(s))]
    return "为" + "、".join(hints) + "留白，不画替代图或占位文字。" if hints else ""


def gallery(slides, output):
    """Standalone review copy. No remote image loads, file links or original EXIF."""
    sections = []
    for slide in slides:
        cards = []
        for item, im in sources(slide, candidates=True):
            im.thumbnail((640, 360))
            im.info.clear()
            buf = io.BytesIO()
            im.save(buf, "PNG")
            src = base64.b64encode(buf.getvalue()).decode("ascii")
            caption = f'<b>{escape(item["id"])}</b> {escape(item["purpose"])}'
            reason = f'<p>推荐理由：{escape(item["reason"])}</p>' if item.get("reason") else ""
            info = " · ".join(escape(item[k]) for k in ("credit", "date"))
            source = escape(item["source"])
            link = urlsplit(item["source"])
            if link.scheme in ("http", "https") and link.hostname and not link.username:
                source = f'<a href="{source}" target="_blank" rel="noopener noreferrer">查看出处 ↗</a>'
            elif link.scheme or Path(item["source"]).is_absolute():
                source = "来源见本地记录"
            cards.append(f'<article><img src="data:image/png;base64,{src}" alt=""><h3>{caption}</h3>'
                         f'{reason}<p>{info}　{source}</p><small>{escape(item["usage"])}</small></article>')
        if cards:
            page = f'P{slide["page"]}' if slide.get("page") else slide["id"]
            sections.append(f'<h2>{escape(page)}　{escape(slide["title"])}</h2><section>'
                            + "".join(cards) + "</section>")
    if not sections:
        raise ValueError("no candidates to show")
    with output.open("x", encoding="utf-8") as f:
        f.write('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>素材候选</title>'
                '<meta name="viewport" content="width=device-width,initial-scale=1"><style>'
                'body{font:16px/1.6 system-ui;margin:32px auto;padding:0 3%;max-width:1400px;color:#173e39;background:#f4f5f1}'
                'section{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(100%,305px),1fr))}'
                'h2{font-size:20px;border-top:1px solid #98afa0;padding-top:14px;margin:28px 0 12px}'
                'article{background:white;padding:16px;overflow-wrap:anywhere;break-inside:avoid}'
                'img{width:100%;height:205px;object-fit:contain}h3{font-size:17px;margin:12px 0 6px}'
                'p,small{font-size:14px;margin:3px 0;color:#475954}b{color:#9a4d22}a{color:#15625a}'
                '</style><h1>素材候选</h1><p>按页查看，回复页码和候选编号即可选图。</p>'
                + "".join(sections) + '</html>')


def rectangle(box, size):
    if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box):
        raise ValueError("measure [x, y, width, height] in pixels")
    x, y, w, h = box
    if min(x, y) < 0 or min(w, h) <= 0 or x+w > size[0] or y+h > size[1]:
        raise ValueError("asset or slide outside canvas")
    return x, y, x+w, y+h


def place(canvas, slide, boxes):
    """Fit originals into measured empty areas without stretching, cropping or repainting."""
    expected = {a["id"] for a in slide.get("real_assets", [])}
    if not isinstance(boxes, dict) or set(boxes) != expected:
        raise ValueError(f'{slide["id"]}: asset_boxes must match approved originals')
    used = []
    for item, im in sources(slide):
        key = item["id"]
        x, y, r, b = rectangle(boxes[key], canvas.size)
        if min(r-x, b-y) < 8:
            raise ValueError(f"{key}: empty or tiny original")
        fitted = ImageOps.contain(im, (r-x, b-y), Image.Resampling.LANCZOS)
        w, h = fitted.size
        x, y = (x+r-w)//2, (y+b-h)//2
        if min(w, h) < 8 or w*h < canvas.width*canvas.height*.0001 or not fitted.getbbox():
            raise ValueError(f"{key}: empty or tiny original")
        if any(x < right and left < x+w and y < bottom and top < y+h for left,top,right,bottom in used):
            raise ValueError(f"{key}: overlapping originals")
        used.append((x, y, x+w, y+h))
        if canvas.crop(used[-1]).tobytes() == fitted.tobytes():
            raise ValueError(f"{key}: clean base already contains this picture")
        canvas.alpha_composite(fitted, (x, y))


def assemble(slides, base, record):
    """One measured slide or board; tile asset boxes are relative to the tile."""
    with Image.open(base) as src:
        canvas = ImageOps.exif_transpose(src).convert("RGBA")
    if canvas.width * 9 != canvas.height * 16:
        raise ValueError("use an exact 16:9 base")
    by_id = {s["id"]: s for s in slides}
    if "preview_tiles" in record:
        if not isinstance(record["preview_tiles"], list) or not record["preview_tiles"]:
            raise ValueError("expected a nonempty array of measured preview tiles")
        seen = set()
        for tile in record["preview_tiles"]:
            if tile["id"] in seen:
                raise ValueError("repeated preview slide")
            seen.add(tile["id"])
            rect = rectangle(tile["box"], canvas.size)
            frame = canvas.crop(rect)
            if frame.width*9 != frame.height*16:
                raise ValueError("preview tile must be 16:9")
            place(frame, by_id[tile["id"]], tile.get("asset_boxes", {}))
            canvas.paste(frame, rect)
    else:
        place(canvas, by_id[record["id"]], record["asset_boxes"])
    return canvas


def compose(slides, base, recipe, output):
    binding = dict(path=str(base.resolve()), sha256=sha256(base))
    canvas = assemble(slides, base, recipe)
    if "preview_tiles" in recipe:
        from preview_rebuild import _save
        record = dict(preview_tiles=[dict(t) for t in recipe["preview_tiles"]])
        _save({"pages": slides}, record, canvas, output)
    else:
        output.mkdir(parents=True, exist_ok=False)
        path = (output / "slide.png").resolve()
        canvas.save(path)
        record = dict(id=recipe["id"], path=str(path), sha256=sha256(path),
                      width=canvas.width, height=canvas.height, asset_boxes=recipe["asset_boxes"])
    record["asset_base"] = binding
    (output / "placement.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def verify_pixels(slides, record, image):
    """Reproduce the approved overlay. Also returns the clean base for reference routing."""
    base = record.get("asset_base")
    if not isinstance(base, dict) or not isinstance(base.get("path"), str):
        raise ValueError("missing asset_base for real originals")
    path = Path(base["path"])
    if not path.is_absolute() or not path.is_file() or sha256(path) != base.get("sha256"):
        raise ValueError("asset_base missing or changed")
    expected = assemble(slides, path, record)
    with Image.open(image) as actual:
        if actual.size != expected.size or actual.convert("RGBA").tobytes() != expected.tobytes():
            raise ValueError("real asset placement does not match the approved image")
    if sha256(Path(image)) == base["sha256"]:
        raise ValueError("real assets need a separate clean base")
    return base


def preview_base(slides, spec, candidate, image):
    if not any(s.get("real_assets") and s["id"] in spec["page_ids"] for s in slides):
        return None
    if spec["format"] == "single":
        if "preview_tiles" in candidate:
            raise ValueError("single preview cannot use a multi-slide placement")
        candidate = dict(candidate, id=spec["page_ids"][0])
    return verify_pixels(slides, candidate, image)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ledger", type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--gallery", type=Path)
    mode.add_argument("--compose", type=Path, metavar="CLEAN_BASE")
    cli.add_argument("--recipe", type=Path)
    cli.add_argument("--out-dir", type=Path)
    args = cli.parse_args()
    try:
        slides = json.loads(args.ledger.read_bytes())["slides"]
        if args.compose:
            if not args.recipe or not args.out_dir:
                cli.error("--compose needs --recipe and --out-dir")
            compose(slides, args.compose, json.loads(args.recipe.read_bytes()), args.out_dir)
        elif args.gallery:
            gallery(slides, args.gallery)
        else:
            for slide in slides:
                if slots := cue(slide):
                    print(slide["id"], slots)
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
        cli.error(str(exc))
