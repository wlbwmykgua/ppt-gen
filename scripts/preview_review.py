"""Review an actual preview board, export only failed tiles, or place their replacements. Offline."""
import argparse
from itertools import combinations
import json
from pathlib import Path

import layout_plan
import slide_prompts
from local_runtime import sha256

# Recorded by the reviewer after looking at pixels, never inferred from slide roles.
FAMILIES = {"scene", "side-art", "band", "columns", "table", "chart", "formula",
            "flow", "timeline", "matrix", "focus", "text", "other"}
ISSUES = {"layout", "art", "type", "copy", "data", "style"}


def repair_ids(plan, candidate):
    """Smallest repair set including all observed defects. At most 2**6 subsets."""
    ids = plan["preview"]["page_ids"]
    review = candidate.get("preview_review")
    if (not isinstance(review, dict) or not candidate.get("sha256")
            or review.get("board_sha256") != candidate["sha256"]):
        raise ValueError("missing or stale preview_review; inspect the current board")
    tiles = review.get("tiles")
    if (not isinstance(tiles, list) or not all(isinstance(t, dict) for t in tiles)
            or [t.get("id") for t in tiles] != ids):
        raise ValueError("preview_review needs each planned tile once, in page order")
    for t in tiles:
        issues = t.get("issues")
        if (not isinstance(t.get("family"), str) or t["family"] not in FAMILIES
                or not isinstance(issues, list)
                or any(not isinstance(i, str) or i not in ISSUES for i in issues)):
            raise ValueError(f"{t['id']}: review family and issues explicitly")
    reason = review.get("repeat_reason", "")
    if not isinstance(reason, str):
        raise ValueError("explain any intentional repetition in repeat_reason")
    mandatory = {t["id"] for t in tiles if t["issues"]}
    if reason.strip():
        return [sid for sid in ids if sid in mandatory]

    # A replaced slot is free to take a new composition. Do not manufacture
    # extra repairs for a clean tile next to an already rejected one.
    optional = [sid for sid in reversed(ids) if sid not in mandatory]
    for count in range(len(optional) + 1):
        for extra in combinations(optional, count):
            change = mandatory.union(extra)
            keep = [None if t["id"] in change else t["family"] for t in tiles]
            if any(a and a == b for a, b in zip(keep, keep[1:])):
                continue
            if len(ids) == 6 and (len(set(keep) - {None}) + len(change) < 4
                                  or keep.count("side-art") > 2):
                continue
            return [sid for sid in ids if sid in change]
    raise ValueError("cannot resolve preview layouts")


def repair_prompts(plan, candidate, *, context, style):
    """Only public art direction and locked screen text leave the review step."""
    targets = repair_ids(plan, candidate)
    fixes = {}
    for tile in candidate["preview_review"]["tiles"]:
        if tile["id"] in targets:
            redraw = not tile["issues"] or {"layout", "art", "style"}.intersection(tile["issues"])
            fallback = ("延续全套字阶与材质，按本页内容重新构图，不复用侧栏插画"
                        if redraw else "只修正原稿中的错误，保留其余构图")
            fixes[tile["id"]] = dict(fix=tile.get("fix") or fallback,
                                     group_rows=tile.get("group_rows") is True)
    return slide_prompts.compile_prompts(plan, context=context, style=style, repair_tiles=fixes)


def run(options, cid, *, output=None, replace=(), context=None, style="", normalize=False):
    data = json.loads(options.read_bytes())
    plan = data["layout_plan"]
    layout_plan.check(plan)
    if plan["schema_version"] != 5 or data.get("selected_id") is not None:
        raise ValueError("use an unselected v5 design board")
    candidate, = [c for c in data["candidates"] if c["id"] == cid]
    if normalize:
        if output is None or replace or style or context:
            raise ValueError("--normalize needs only a fresh --out-dir")
        import preview_rebuild
        fresh = preview_rebuild.normalize(plan, candidate, output)
        save_options(data, candidate, fresh, output)
        return None  # no review yet; never report an empty repair set
    image = Path(candidate["image"])
    prompt = Path(candidate["prompt_file"])
    if sha256(image) != candidate["sha256"] or sha256(prompt) != candidate["prompt_sha256"]:
        raise ValueError("preview image or prompt changed")
    from validate_delivery import check_preview_board
    check_preview_board(plan, candidate, image, prompt, pending=True)
    ids = repair_ids(plan, candidate)
    if output is None:
        if replace:
            raise ValueError("--replace requires a fresh --out-dir")
        return ids
    if not ids:
        raise ValueError("no tiles to repair")
    for sid in ids:
        if sum(sid in step["replaced_ids"] for step in candidate.get("rebuild_history", [])) >= 2:
            raise ValueError(f"{sid}: retry limit reached; change method or report blocker")
    if replace:
        from preview_rebuild import rebuild
        paths = {s: Path(path) for s, path in (item.split("=", 1) for item in replace)}
        if len(paths) != len(replace) or set(paths) != set(ids):
            raise ValueError(f"replace exactly these failed preview IDs: {ids}")
        fresh = rebuild(plan, candidate, paths, output)
        save_options(data, candidate, fresh, output)
    else:
        if not style.strip():
            raise ValueError("pass --style with the same short art direction")
        entries = repair_prompts(plan, candidate, context=context, style=style)
        output.mkdir(parents=True, exist_ok=False)
        for entry in entries:
            path = output / f"{entry['page']:03}.txt"
            path.write_text(entry["prompt"], encoding="utf-8")
    return ids


def save_options(data, candidate, fresh, output):
    data["candidates"][data["candidates"].index(candidate)] = fresh
    with (output / "style-options.json").open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("options", type=Path)
    cli.add_argument("cid", help="unselected candidate ID")
    cli.add_argument("--out-dir", type=Path, dest="output", help="omit for check only")
    cli.add_argument("--style", default="", help="art direction for repair prompts")
    cli.add_argument("--context", help="same language and occasion as initial board")
    cli.add_argument("--replace", action="append", default=[], metavar="SLIDE_ID=PATH")
    cli.add_argument("--normalize", action="store_true", help="pad measured original_boxes; inspect before repair")
    try:
        ids = run(**vars(cli.parse_args()))
        print(json.dumps({"review": "pending"} if ids is None else {"repair_ids": ids}, ensure_ascii=False))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        cli.error(str(exc))
