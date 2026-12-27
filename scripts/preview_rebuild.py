"""Replace audited preview frames in a fresh board, without reflowing any content."""
from copy import deepcopy
import json
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageStat

import layout_plan
from slide_prompts import board_language, english_label
from compose_template_overview import blend, font_candidates, luminance, parse_color, truncate
from local_runtime import sha256


def _paper_ink(captions):
    """Use only explicit swatches; never sample photographs for label colors."""
    palette = captions.get("palette")
    colors = [parse_color(c, "#FFFFFF") for c in palette
              if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)] if isinstance(palette, list) else []
    ink = min(colors, key=luminance, default=(36, 55, 58))
    paper = max(colors, key=luminance, default=(240, 241, 239))
    if luminance(ink) > 100:
        ink = (36, 55, 58)
    if luminance(paper) < 212:
        paper = (248, 248, 246)
    return blend(paper, ink, .045), ink


def _captions(board, proof, plan, free, ink):
    """Label the outer margins only, using public text. Never print review notes."""

    data = json.loads(Path(plan["outline"]["path"]).read_bytes())
    slides = {s["id"]: s for s in data["slides"]}
    captions = proof["parameters"]
    title = data.get("preview_title") or data.get("deck", {}).get("title") or data["slides"][0]["title"]
    palette = captions.get("palette")
    palette = palette if isinstance(palette, list) and all(isinstance(c, str) for c in palette) else []
    face = Path(__file__).resolve().parents[1]/"assets/fonts/lxgwwenkai/LXGWWenKai-Regular.ttf"
    serif = re.search(r"宋体|明朝|(?<!sans[- ])\bserif\b", str(captions.get("type")), re.I)
    paths = font_candidates(Path("/System/Library/Fonts/Supplemental/Songti.ttc") if serif else None, {})
    path = next((p for p in [*paths[:5], face, *paths[5:]] if p.is_file()), None)
    if not path or board.width < 480:
        return  # keep the unlabelled proof; supply the key beside it during review
    draw = ImageDraw.Draw(board)
    width = board.width
    size = max(9, min(width//72, free//10))
    margin = proof["preview_tiles"][0]["box"][0]

    def label(x, y, value, span, scale=1, anchor="lm"):
        font = ImageFont.truetype(str(path), round(size*scale))
        value = truncate(draw, value, font, span)
        draw.text((x, y), value, anchor=anchor, font=font, fill=ink)

    name = captions.get("name")
    span = width - 2*margin
    if isinstance(name, str) and name.strip():
        label(width-margin, free*3//16, name, span//3, 1, "rm")
        span = span*3//5
    label(margin, free*3//16, title, span, 1.8)
    rule = blend(board.getpixel((0, 0))[:3], ink, .5)
    for y in (free*5//16, board.height-free//5):
        draw.line((margin, y, width-margin, y), fill=rule, width=max(1, size//24))
    for tile in proof["preview_tiles"]:
        x,y,w,h = tile["box"]
        s = slides[tile["id"]]
        caption = english_label(s) if board_language(data) == "en" else s.get("preview_label") or s["title"]
        label(x, y+h+free//12, f'{s["page"]:02}    {caption}', w, .85)
    key = [v for v in [captions.get("type"), *palette] if isinstance(v, str)]
    baseline = board.height-free//10
    x = margin
    for color in palette[:5]:
        if re.fullmatch(r"#[a-fA-F0-9]{6}", color):
            draw.rectangle((x, baseline-size//2, x+2*size, baseline+size//2), fill=color, outline=rule)
            x += round(2.4*size)
    label(x, baseline, "    ·    ".join(key), width-margin-x, .9)


def _sheet(plan, fresh, unit):
    """Lay out a new proof. Existing sheets are never reflowed for a partial repair."""
    spec = plan["preview"]
    ids = spec["page_ids"]
    cols, rows = spec["columns"], spec["rows"]
    w, h = 16*unit, 9*unit
    gap = max(1, round(unit/20))
    size = max(unit*cols+(cols+2)*gap, (unit*rows*13+9)//10)
    paper, ink = _paper_ink(fresh["parameters"])
    board = Image.new("RGBA", (16*size, 9*size), paper)
    free = board.height-rows*h
    top, pitch = free*3//8, h+free//4
    fresh["preview_tiles"] = []
    for i, sid in enumerate(ids):
        row, col = divmod(i, cols)
        count = min(cols, len(ids)-row*cols)
        x = (board.width-count*w-(count-1)*16*gap)//2 + col*(w+16*gap)
        y = top + row*pitch
        fresh["preview_tiles"].append(dict(id=sid, box=[x,y,w,h]))
    _captions(board, fresh, plan, free, ink)
    return board


def normalize(plan, candidate, output):
    """Recover a raw board from measured frames. Pad, never rescale or guess crops."""
    from slide_references import artwork
    from validate_delivery import check_preview_board, check_preview_prompt

    layout_plan.check(plan)
    spec = plan.get("preview") or {}
    if (plan["schema_version"] != 5 or spec.get("format") != "board" or
            not isinstance(candidate.get("original_boxes"), dict) or
            any(k in candidate for k in ("preview_tiles", "rebuild_history", "reference_basis", "original_source"))):
        raise ValueError("normalize only a fresh raw v5 board with measured original_boxes")
    prompt = Path(candidate["prompt_file"])
    if not prompt.is_absolute() or sha256(prompt) != candidate["prompt_sha256"]:
        raise ValueError("missing or stale prompt")
    check_preview_prompt(plan, prompt)
    if not isinstance(candidate.get("parameters"), dict) or not candidate["parameters"]:
        raise ValueError("supply the reviewed style parameters for the board key")
    fresh = deepcopy(candidate)
    fresh.update(original_source=candidate["image"], original_sha256=candidate["sha256"])
    frames, _, _ = artwork(fresh, spec)
    unit = max(max((im.width+15)//16, (im.height+8)//9) for im in frames.values())
    board = _sheet(plan, fresh, unit)
    for tile in fresh["preview_tiles"]:
        sid = tile["id"]
        frame = frames[sid]
        x, y, w, h = tile["box"]
        if frame.width*frame.height < .70*w*h:
            raise ValueError(f"{sid}: excessive padding; recheck bounds or regenerate")
        dx, dy = (w-frame.width)//2, (h-frame.height)//2
        board.paste(tuple(ImageStat.Stat(frame).median), (x,y,x+w,y+h))
        board.paste(frame, (x+dx, y+dy))
    _save(plan, fresh, board, output)
    check_preview_board(plan, fresh, Path(fresh["image"]), prompt, pending=True)
    return fresh


def rebuild(plan, candidate, replacements, output):
    """Map actual slide IDs (not slot numbers) to new artwork. Return an unreviewed candidate."""
    from validate_delivery import check_preview_board

    layout_plan.check(plan)
    spec = plan.get("preview")
    if not spec or spec["format"] != "board" or plan["schema_version"] not in (4, 5):
        raise ValueError("need a full-copy preview board")
    if not replacements or not set(replacements) <= set(spec["page_ids"]):
        raise ValueError("replace one or more planned preview IDs")
    image, prompt = Path(candidate["image"]), Path(candidate["prompt_file"])
    if sha256(image) != candidate["sha256"] or sha256(prompt) != candidate["prompt_sha256"]:
        raise ValueError("preview image or prompt changed")
    check_preview_board(plan, candidate, image, prompt, pending=True)
    with Image.open(image) as src:
        board = ImageOps.exif_transpose(src).convert("RGBA")
    if (board.width * 9 != board.height * 16 or board.width != candidate.get("width", board.width)
            or board.height != candidate.get("height", board.height)):
        raise ValueError("expected verified 16:9 preview board dimensions")

    fresh = deepcopy(candidate)
    step = {k: fresh[k] for k in ("image", "sha256", "original_source", "original_sha256",
                                  "original_boxes") if k in fresh}
    # Preserve the source for untouched pages. The new board is a style reference,
    # not a lower-resolution replacement for all the original artwork.
    if not step.get("original_source") or fresh.get("reference_basis") == "approved-preview":
        step.update(original_source=step["image"], original_sha256=step["sha256"],
                    original_boxes={t["id"]: t["box"] for t in fresh["preview_tiles"]})
    elif not step.get("original_boxes") and step.get("original_sha256") == step["sha256"]:
        step["original_boxes"] = {t["id"]: t["box"] for t in fresh["preview_tiles"]}
    step.update(frame_sources=1, replaced_ids=[], replacements=[])
    fresh.setdefault("rebuild_history", []).append(step)
    if (plan["schema_version"] == 5 and set(replacements) == set(spec["page_ids"])
            and isinstance(fresh.get("parameters"), dict)):
        # An entirely redrawn set needn't inherit the raw grid's tiny labels.
        # Limit proof tiles to 1024 x 576; preserve full originals for reuse.
        unit = 64
        for path in replacements.values():
            with Image.open(path) as src:
                unit = min(unit, max(src.size)//16, min(src.size)//9)
        if unit > max(t["box"][2] for t in fresh["preview_tiles"]) // 16:
            board = _sheet(plan, fresh, unit)
    for tile in fresh["preview_tiles"]:
        sid = tile["id"]
        if sid not in replacements:
            continue
        x, y, w, h = tile["box"]
        path = Path(replacements[sid]).resolve()
        with Image.open(path) as src:
            art = ImageOps.exif_transpose(src).convert("RGBA")
        # Only tolerate small raster rounding. Never fill the frame by clipping or stretching.
        if abs(art.width / art.height / (16 / 9) - 1) > .03:
            raise ValueError(f"{sid}: redraw replacement near 16:9")
        fitted = ImageOps.pad(art, (w, h), Image.Resampling.LANCZOS, color=art.getpixel((0, 0)))
        board.paste(fitted, (x, y))
        step["replaced_ids"].append(sid)
        step["replacements"].append(dict(id=sid, path=str(path), sha256=sha256(path)))

    boxes = _save(plan, fresh, board, output)
    # Paired style references always show the repaired board.
    fresh.update(original_source=fresh["image"], original_sha256=fresh["sha256"], original_boxes=boxes)
    return fresh


def _save(plan, fresh, board, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    output = output.resolve()
    (output / "tiles").mkdir()
    result = output / "board.png"
    board.save(result)
    pages = {p["id"]: p["page"] for p in plan["pages"]}
    boxes = {}
    for tile in fresh["preview_tiles"]:
        sid = tile["id"]
        x, y, w, h = boxes[sid] = tile["box"]
        dest = output / "tiles" / f"{pages[sid]:02}.png"
        board.crop((x, y, x+w, y+h)).save(dest)
        tile.update(path=str(dest), sha256=sha256(dest))

    for field in ("score", "review", "preview_review", "reference_basis", "postprocess"):
        fresh.pop(field, None)
    digest = sha256(result)
    fresh.update(image=str(result), sha256=digest, width=board.width, height=board.height,
                 hard_gate="pending")
    return boxes
