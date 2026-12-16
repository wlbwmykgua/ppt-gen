"""Replace audited preview frames in a fresh board, without reflowing any content."""
from copy import deepcopy
from pathlib import Path

from PIL import Image, ImageOps

import layout_plan
from local_runtime import sha256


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
    step.update(replaced_ids=[], replacements=[])
    fresh.setdefault("rebuild_history", []).append(step)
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

    # Subsequent redraws must use the repaired artwork, not the rejected generation.
    for field in ("score", "review", "preview_review", "reference_basis", "postprocess"):
        fresh.pop(field, None)
    digest = sha256(result)
    fresh.update(image=str(result), sha256=digest, width=board.width, height=board.height,
                 original_source=str(result), original_sha256=digest, original_boxes=boxes,
                 hard_gate="pending")
    return fresh
