"""Compile the designer's per-page decisions, not a keyword-based deck template."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from slide_defaults import design_mode, resolve
from content_review import check_ledger
import real_assets

LEGACY = ("cover", "section", "narrative", "comparison", "data-chart", "conclusion")
SPACE = {
    "airy": "一个主焦点，优先预留约一半相连静区。留空处不要补画，不用装饰卡。",
    "balanced": "主证据最大，解释贴近证据，预留约三分之一连贯静区，避免等权卡片。",
    "compact": "按阅读顺序紧凑对齐，保留组间空隙和页边距；用字重代替多层底框。"
}


def plan_preview(slides, anchor, preview_format="board", preview_ids=None):
    """Select one shared set, in narrative order. Roles come from the reviewed outline."""
    if preview_format not in ("board", "single"):
        raise ValueError("preview_format must be board or single")
    if anchor is None:
        return None
    ids = [s["id"] for s in slides]
    size = 1 if preview_format == "single" else min(6, len(ids))
    if preview_ids is not None:
        if (not isinstance(preview_ids, list) or len(preview_ids) != size or
                [sid for sid in ids if sid in preview_ids] != preview_ids or anchor not in preview_ids):
            raise ValueError("preview_ids must be distinct, in outline order, include the anchor and match preview size")
        chosen = preview_ids
    else:
        def role(slide):
            return slide.get("preview_role") or slide.get("visual_type") or slide["layout"]["id"]

        main = [s for s in slides if not s.get("appendix")]
        pool = main if len(main) >= size else slides
        selected = {anchor}
        if size > 1:
            selected.add(pool[0]["id"])
        # Prefer complementary reading tasks, including late pages. Never infer claims from titles.
        families = (("cover",), ("comparison", "pair", "pricing"), ("case", "example", "scene"),
                    ("chart", "data-chart", "metrics", "table"), ("process", "timeline", "flow"))
        for group in families:
            if len(selected) >= size:
                break
            if not any(s["id"] in selected and role(s) in group for s in slides):
                match = next((s for s in pool if role(s) in group), None)
                if match:
                    selected.add(match["id"])
        used = {s["layout"]["id"] for s in slides if s["id"] in selected}
        for s in sorted(pool, key=lambda s: bool(s.get("appendix"))):
            if len(selected) < size and s["layout"]["id"] not in used:
                selected.add(s["id"])
                used.add(s["layout"]["id"])
        for s in pool:
            if len(selected) < size:
                selected.add(s["id"])
        chosen = [sid for sid in ids if sid in selected]
    cols, rows, _ = grid(size)
    return {"format": "board" if size > 1 else "single", "page_ids": chosen,
            "columns": cols, "rows": rows}


def compile_pages(slides, whitespace, sample_id=None, preview_format="board", preview_ids=None):
    if not isinstance(slides, list) or not slides or whitespace not in SPACE:
        raise ValueError("need the complete ordered outline and a valid whitespace setting")
    pages, layouts, seen = [], [], set()
    for n, slide in enumerate(slides, 1):
        if not isinstance(slide, dict) or slide.get("page") != n or type(slide["page"]) != int:
            raise ValueError(f"expected outline page {n}")
        sid, layout = slide.get("id"), slide.get("layout")
        if not isinstance(sid, str) or not sid.strip() or sid in seen:
            raise ValueError(f"invalid or repeated slide id at {n}")
        seen.add(sid)
        if "real_assets" in slide:
            real_assets.cue(slide)  # Verify the selected local bytes before design.
        if not isinstance(layout, dict) or not all(
            isinstance(v, str) and v.strip() for v in
            (slide.get("title"), slide.get("purpose"), layout.get("id"), layout.get("focus"),
             layout.get("reason"), layout.get("composition"))
        ):
            raise ValueError(f"page {n}: read the whole outline and supply title, purpose and layout id/focus/reason/composition")
        role = layout["id"]
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", role):
            raise ValueError(f"page {n}: use a short stable layout id")
        if role not in layouts:
            layouts.append(role)
        space = layout.get("whitespace", whitespace)
        if space not in SPACE:
            raise ValueError(f"page {n}: invalid whitespace")
        pages.append({"page": n, "id": sid, "layout_id": role, "focus": layout["focus"],
                      "reason": layout["reason"], "composition": layout["composition"],
                      "whitespace": space})
    if sample_id is not None and sample_id not in seen:
        raise ValueError("preview id not in this outline")
    return {"schema_version": 4, "layouts": layouts, "pages": pages, "whitespace": whitespace,
            "preview": plan_preview(slides, sample_id, preview_format, preview_ids),
            "comparison_content_id": sample_id}


def from_file(path, whitespace=None, sample_id=None, *, archived=False):
    path = Path(path).resolve()
    raw = path.read_bytes()
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("schema_version") != 1 or data.get("status") == "draft":
        raise ValueError("expected reviewed outline schema_version 1")
    scene, density, default_space = resolve(data, archived=archived)
    if archived and "design_mode" in data:
        raise ValueError("layout plan must retain the explicit design mode")
    if "content_baseline" in data or any(isinstance(s, dict) and "point_ids" in s for s in data.get("slides") or []):
        issues = check_ledger(data)["errors"]
        if issues:
            raise ValueError("content review: " + "; ".join(issues))
    plan = compile_pages(data.get("slides"), default_space if whitespace is None else whitespace, sample_id,
                         data.get("preview_format", "board"), data.get("preview_ids"))
    # Only new, multi-page design previews need the rendered-composition gate.
    if ((plan["preview"] or {}).get("format") == "board"
            and not data.get("fixed_design") and not data.get("reconstruction")):
        plan["schema_version"] = 5
    plan["scene"] = scene
    plan["density"] = density
    if not archived:
        plan["design_mode"] = design_mode(data, scene)
    plan["outline"] = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}
    return plan


def check(plan, ledger=None):
    if not isinstance(plan, dict) or not isinstance(plan.get("outline"), dict):
        raise ValueError("missing layout plan or outline binding")
    path = Path(plan["outline"]["path"])
    if not path.is_absolute() or (ledger and path.resolve() != Path(ledger).resolve()):
        raise ValueError("layout plan must bind the current absolute outline")
    expected = from_file(path, plan["whitespace"], plan["comparison_content_id"],
                         archived="design_mode" not in plan)
    # A moved archive may still have an absolute symlink at its original
    # location. Verify the same resolved file and bytes, not path spelling.
    if path.resolve() == Path(expected["outline"]["path"]):
        expected["outline"]["path"] = str(path)
    if "density" not in plan and "scene" not in plan:
        # Earlier plans and their bound reference prompts must remain reproducible.
        expected.pop("scene")
        expected.pop("density")
    if plan.get("schema_version") in (1, 2, 3, 4):
        expected["schema_version"] = plan["schema_version"]
        if plan["schema_version"] < 3:
            expected.pop("preview")
    if plan.get("schema_version") == 1:
        # Verify old plans exactly, but never forward these design notes to imagegen.
        for p in expected["pages"]:
            p["prompt"] = f"唯一视觉重心：{p['focus']}。{p['composition']}。{SPACE[p['whitespace']]}"
    if plan != expected:
        raise ValueError("layout plan is stale, incomplete or reordered; re-read the full outline")
    return plan["layouts"]


def layout_ids(visual):
    if "layout_plan" in visual:
        ids = check(visual["layout_plan"])
        if visual.get("layouts") != ids:
            raise ValueError("layouts must match the plan in first-use order")
        return ids
    if sorted(visual.get("layouts", [])) != sorted(LEGACY):
        raise ValueError("custom layouts require a verified layout_plan")
    return list(LEGACY)


def grid(count):
    """Largest exact 16:9 tiles fitting a 1808 x 708 region with captions."""
    if count < 1:
        raise ValueError("no layouts")
    options = []
    for cols in range(1, min(count, 12) + 1):
        rows = (count + cols - 1) // cols
        k = min((1808 - 28*(cols-1)) // (16*cols), (708 - 30*rows - 18*(rows-1)) // (9*rows))
        options.append((k, -rows*cols, cols, rows))
    k, _, cols, rows = max(options)
    if k < 10:
        raise ValueError("thumbnails would be unreadable; regroup related layout variants before composing")
    return cols, rows, (16*k, 9*k)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outline", type=Path)
    parser.add_argument("--whitespace", choices=SPACE, help="override outline or scene spacing")
    parser.add_argument("--sample-id", help="anchor included on every preview board; omit when skipping previews")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = from_file(args.outline, args.whitespace, args.sample_id)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(plan, target, ensure_ascii=False, indent=2)
    print(f"{len(plan['pages'])} pages, {len(plan['layouts'])} layouts: " + ", ".join(plan["layouts"]))
    if plan["preview"]:
        print("Preview:", json.dumps(plan["preview"], ensure_ascii=False))
