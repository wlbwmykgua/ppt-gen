"""Bind a slide request to pixels from the chosen artwork, never a typeset proxy."""
import argparse
import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageOps
from slide_defaults import is_content
import real_assets


REDRAW = "以图1为原稿，高清复绘成一张16:9 PPT。保留构图、笔触和重点层级，文字与数字严格以本页原文为准："
PAIRED = "以图1为原稿，图2仅供风格参考。高清复绘成一张16:9 PPT。保留图1构图、笔触和重点层级，文字与数字严格以本页原文为准："
ADAPT = "图1只参考视觉风格，不沿用它的文字或插图。按本页内容自然组织一张16:9 PPT"
SUBJECT = "图1是同一主体的视觉参考，保留外形、材质和配色，延续设计语言。按本页内容重新构图，16:9 PPT"


def direction(slide, page, redraw, paired, plan, deck, *, policy=4):
    from slide_prompts import page_direction, visual_cue

    cue = visual_cue(slide, preserve_groups=redraw and plan["schema_version"] == 5,
                     academic=policy >= 4 and plan.get("design_mode") == "academic",
                     redraw=redraw)
    cue += real_assets.prompt(slide)
    if redraw:
        header = PAIRED if paired else REDRAW
        if cue:
            header = header.replace("，文字与数字", "。" + cue + "文字与数字")
        return "redraw", "source", header
    role = slide.get("reference_kind", "style")
    if role not in ("subject", "style"):
        raise ValueError("reference_kind must be style or subject")
    header = SUBJECT if role == "subject" else ADAPT
    design = page_direction(plan, deck, slide, page, reference=True, archived=policy < 3, previous=policy < 4)
    if design:
        header += "，" + design
    return ("continuity" if role == "subject" else "adapt", role,
            header + ("。" + cue if cue else "，") + "只呈现以下原文：")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_bytes(path, expected):
    if not isinstance(path, str) or not Path(path).is_absolute():
        raise ValueError("reference requires an absolute file path")
    raw = Path(path).read_bytes()
    if digest(raw) != expected:
        raise ValueError(f"reference hash mismatch: {path}")
    return raw


def _measured(candidate, spec):
    """Extract raw, measured evidence. These are inputs, not deliverable 16:9 slides."""
    source, sha = candidate.get("original_source"), candidate.get("original_sha256")
    if candidate.get("reference_basis") == "approved-preview":
        source, sha = candidate["image"], candidate["sha256"]
    with Image.open(io.BytesIO(checked_bytes(source, sha))) as im:
        board = ImageOps.exif_transpose(im).convert("RGBA")
    ids = spec["page_ids"]
    if spec["format"] == "single":
        return {ids[0]: board}, source, sha
    boxes = candidate.get("original_boxes")
    if candidate.get("reference_basis") == "approved-preview" or (boxes is None and sha == candidate["sha256"]):
        boxes = {t["id"]: t["box"] for t in candidate["preview_tiles"]}
    if not isinstance(boxes, dict) or set(boxes) != set(ids):
        raise ValueError("measure original_boxes for each page ID on the original source, not the reflow")
    frames = {}
    cols, rows = spec["columns"], spec["rows"]
    for i, sid in enumerate(ids):
        box = boxes[sid]
        if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box):
            raise ValueError(f"{sid}: measure [x,y,width,height] on original_source")
        x, y, w, h = box
        if (min(x, y) < 0 or x+w > board.width or y+h > board.height or
                w*cols < board.width*.5 or h*rows < board.height*.3 or not 1.3*h <= w <= 2.3*h):
            raise ValueError(f"{sid}: original frame is clipped or implausible")
        if i % cols:
            left, top, width, height = boxes[ids[i-1]]
            if x < left+width or abs(top-y) > .2*min(h, height):
                raise ValueError("original frames overlap or are out of order")
        if i >= cols and y < max(sum(boxes[k][1::2]) for k in ids[:i//cols*cols]):
            raise ValueError("original rows overlap or are out of order")
        frames[sid] = board.crop((x, y, x+w, y+h))
    return frames, source, sha


def artwork(candidate, spec):
    """Use unscaled frame sources for redraw and the newest whole board for style."""
    frames, source, sha = _measured(candidate, spec)
    history = [step for step in candidate.get("rebuild_history", []) if step.get("frame_sources") == 1]
    if history and candidate.get("reference_basis") != "approved-preview":
        # Only a new-style rebuild has frame-level provenance. Leave archived indices
        # reproducible. Do not read an obsolete repair superseded by a later one.
        originals, _, _ = _measured(history[0], spec)
        latest = {}
        for step in history:
            if [item["id"] for item in step["replacements"]] != step["replaced_ids"]:
                raise ValueError("repaired page IDs differ from their sources")
            latest.update({item["id"]: item for item in step["replacements"]})
        for sid, item in latest.items():
            if sid not in frames:
                raise ValueError("unknown repaired page ID")
            with Image.open(io.BytesIO(checked_bytes(item["path"], item["sha256"]))) as im:
                frame = ImageOps.exif_transpose(im).convert("RGBA")
            proof = frames[sid]
            fitted = ImageOps.pad(frame, proof.size, Image.Resampling.LANCZOS, color=frame.getpixel((0, 0)))
            if fitted.tobytes() != proof.tobytes():
                raise ValueError(f"{sid}: repaired artwork does not match its preview")
            originals[sid] = frame
        frames = originals
    return frames, source, sha


def select(plan, options_path):
    raw = options_path.read_bytes()
    options = json.loads(raw)
    spec = plan.get("preview")
    if (not spec or plan.get("schema_version") not in (4, 5) or options.get("layout_plan") != plan):
        raise ValueError("use the selected board bound to the current layout plan")
    if options.get("generation_provenance", {}).get("data_handling") != "standard":
        raise ValueError("imagegen requires standard data handling; no local-only uploads")
    selected = options.get("selected_id")
    choices = [c for c in options["candidates"] if c["id"] == selected]
    if not selected or len(choices) != 1 or not (options.get("selected_reason") or "").strip():
        raise ValueError("finish style selection before compiling reference prompts")
    choice = choices[0]
    if choice.get("hard_gate") != "passed":
        raise ValueError("selected style failed review")
    with Image.open(io.BytesIO(checked_bytes(choice["image"], choice["sha256"]))) as proof:
        proof.load()
        if proof.size != (choice["width"], choice["height"]) or proof.width*9 != proof.height*16:
            raise ValueError("selected preview must be exact 16:9 with verified dimensions")
    checked_bytes(choice["prompt_file"], choice["prompt_sha256"])
    if spec["format"] == "board":
        from validate_delivery import check_preview_board
        check_preview_board(plan, choice, Path(choice["image"]), Path(choice["prompt_file"]))
    # A composed preview is for the audience. Never send an inserted original
    # back as a redraw, an unrelated style anchor, or a paired board.
    slides = json.loads(checked_bytes(plan["outline"]["path"], plan["outline"]["sha256"]))["slides"]
    base = real_assets.preview_base(slides, spec, choice, choice["image"])
    if base:
        clean = dict(original_source=base["path"], original_sha256=base["sha256"],
                     original_boxes={t["id"]:t["box"] for t in choice.get("preview_tiles", [])})
        frames, source, sha = _measured(clean, spec)
    else:
        frames, source, sha = artwork(choice, spec)
    binding = dict(path=str(options_path.resolve()), sha256=digest(raw), selected_id=selected,
                   original_source=source, original_sha256=sha)
    return frames, binding


def anchor_for(page, plan, frames, overrides, slides=None):
    sid = page["id"]
    if sid in frames:
        return sid
    if sid in overrides:
        return overrides[sid]
    # Do not let a mascot, end card or cover become the default for a new reading task.
    candidates = [p for p in plan["pages"] if p["id"] in frames]
    if slides is not None:
        def source(p):
            return slides[p["page"]-1]
        def task(s):
            return s.get("preview_role") or s.get("visual_type") or s["layout"]["id"]
        target=source(page)
        if is_content(target):
            candidates=[p for p in candidates if is_content(source(p))]
        if candidates:
            def priority(p):
                other=source(p)
                return (bool(other.get("appendix"))!=bool(target.get("appendix")),
                        task(other)!=task(target), p["layout_id"]!=page["layout_id"],
                        p["whitespace"]!=page["whitespace"], abs(page["page"]-p["page"]))
            return min(candidates,key=priority)["id"]
    # Reproduce pre-policy indexes against their original layout-only rule.
    same = [p for p in candidates if p["layout_id"] == page["layout_id"]]
    if not same:
        same = [p for p in candidates if p["layout_id"] not in ("cover", "section", "closing")]
    if not same:
        raise ValueError(f"{sid}: choose a suitable --anchor target-id=sample-id")
    return min(same, key=lambda p: (p["whitespace"] != page["whitespace"],
                                    abs(page["page"] - p["page"])))["id"]


def bind(plan, entries, output, options_path, mode, anchors, *, write=True, policy=4):
    frames, binding = select(plan, options_path)
    pages = {p["id"]: p for p in plan["pages"]}
    overrides = {}
    for item in anchors:
        sid, _, anchor = item.partition("=")
        if sid not in pages or sid in frames or sid in overrides or anchor not in frames:
            raise ValueError("use a distinct --anchor unshown-page-id=sample-id")
        overrides[sid] = anchor
    if mode not in ("single", "paired"):
        raise ValueError("unknown reference mode")
    paired = mode == "paired" and len(frames) > 1
    deck = json.loads(checked_bytes(plan["outline"]["path"], plan["outline"]["sha256"]))
    if deck.get("data_handling", "standard") != "standard":
        raise ValueError("this outline disallows remote references")
    slides = deck["slides"]
    if policy not in (1, 2, 3, 4):
        raise ValueError("unknown reference selection policy")
    if policy >= 2:
        binding["reference_policy"]=policy
    sources = {}
    for entry in entries:
        sid = entry["id"]
        anchor = anchor_for(pages[sid], plan, frames, overrides, slides if policy >= 2 else None)
        redraw = sid == anchor
        if anchor not in sources:
            # Never use a ledger-supplied ID as a filesystem component.
            file = output / "references" / f'{pages[anchor]["page"]:03}.png'
            buf = io.BytesIO()
            frames[anchor].save(buf, "PNG")
            sources[anchor] = (file, buf.getvalue())
        file, raw = sources[anchor]
        slide = slides[entry["page"]-1]
        route, role, header = direction(slide, pages[sid], redraw, paired, plan, deck, policy=policy)
        if role == "subject" and sid not in overrides:
            raise ValueError(f"{sid}: specify --anchor for the exact recurring subject")
        refs = [dict(path=str(file.resolve()), sha256=digest(raw), role=role)]
        if redraw and paired:
            refs.append(dict(path=binding["original_source"], sha256=binding["original_sha256"], role="style"))
        entry.update(route=route, anchor_id=anchor, references=refs,
                     prompt=header + "\n" + entry["prompt"].split("\n", 1)[1])
    binding.update(mode=mode, anchors=list(anchors))
    if write:
        output.mkdir(parents=True, exist_ok=False)
        (output / "references").mkdir()
        for file, raw in sources.values():
            file.write_bytes(raw)
    return binding


def request(index_path, sid):
    """Recompute this page's binding before exposing a tool payload (no remote call)."""
    from slide_prompts import compile_prompts

    index = json.loads(index_path.read_bytes())
    binding = index["style_options"]
    options = json.loads(checked_bytes(binding["path"], binding["sha256"]))
    plan = options["layout_plan"]
    if plan["outline"] != index["outline"]:
        raise ValueError("outline binding changed")
    entry, = [p for p in compile_prompts(plan) if p["id"] == sid]
    actual, = [p for p in index["pages"] if p["id"] == sid]
    expected = bind(plan, [entry], index_path.parent, Path(binding["path"]),
                    binding["mode"], binding["anchors"], write=False, policy=binding.get("reference_policy",1))
    prompt = entry.pop("prompt")
    if binding != expected or any(actual[k] != v for k, v in entry.items()):
        raise ValueError(f"{sid}: reference mapping changed")
    if checked_bytes(actual["prompt_file"], actual["prompt_sha256"]) != prompt.encode("utf-8"):
        raise ValueError(f"{sid}: prompt does not match approved copy and references")
    paths = []
    for ref in entry["references"]:
        checked_bytes(ref["path"], ref["sha256"])
        paths.append(ref["path"])
    return {"prompt": prompt, "referenced_image_paths": paths, "transparent_background": False}


def seed_request(plan_path, sid, seed, data_handling):
    """No-board workflow: one verified style or product reference, never a whole preview."""
    from slide_prompts import compile_prompts

    plan = json.loads(plan_path.read_bytes())
    if data_handling != "standard" or plan.get("preview"):
        raise ValueError("seed is only for standard data handling without planned previews")
    entry, = [p for p in compile_prompts(plan) if p["id"] == sid]
    deck = json.loads(checked_bytes(plan["outline"]["path"], plan["outline"]["sha256"]))
    if deck.get("data_handling", "standard") != "standard":
        raise ValueError("this outline disallows remote references")
    originals = {a["sha256"] for s in deck["slides"] for a in s.get("real_assets", [])}
    if originals:
        # A composite has a different digest from every original it contains.
        # Only resolve the pre-insertion artwork from a verified local placement.
        if seed.name != "placement.json":
            raise ValueError("use the clean style seed via the placed slide's placement.json")
        record = json.loads(seed.read_bytes())
        if (not isinstance(record, dict) or "preview_tiles" in record
                or not any(s["id"] == record.get("id") and s.get("real_assets") for s in deck["slides"])):
            raise ValueError("expected a single placed slide with originals")
        checked_bytes(record["path"], record["sha256"])
        base = real_assets.verify_pixels(deck["slides"], record, record["path"])
        if base["sha256"] in originals:
            raise ValueError("clean style seed must not be an original")
        seed = Path(base["path"])
    with Image.open(seed) as im:
        im.load()
    n = entry["page"] - 1
    _, _, header = direction(deck["slides"][n], plan["pages"][n], False, False, plan, deck)
    return {"prompt": header + "\n" + entry["prompt"].split("\n", 1)[1],
            "referenced_image_paths": [str(seed.resolve())], "transparent_background": False}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Verify and print one local imagegen request; does not send it.")
    cli.add_argument("index", type=Path, help="production index.json, or layout-plan.json with --seed")
    cli.add_argument("--id", required=True, help="stable slide ID, not board position")
    cli.add_argument("--seed", type=Path, help="only when no board was planned: one approved reference")
    cli.add_argument("--data-handling", choices=("standard", "local-only"))
    args = cli.parse_args()
    try:
        if args.data_handling == "local-only":
            cli.error("no image generation allowed under local-only")
        payload = (seed_request(args.index, args.id, args.seed, args.data_handling)
                   if args.seed else request(args.index, args.id))
        print(json.dumps(payload, ensure_ascii=False))
    except (KeyError, ValueError, OSError, TypeError) as exc:
        cli.error(str(exc))
