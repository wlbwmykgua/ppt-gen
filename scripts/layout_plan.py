"""Compile the designer's per-page decisions, not a keyword-based deck template."""
import argparse
import hashlib
import json
import re
from pathlib import Path

LEGACY = ("cover", "section", "narrative", "comparison", "data-chart", "conclusion")
SPACE = {
    "airy": "一个主焦点，优先预留约一半相连静区。留空处不要补画，不用装饰卡。",
    "balanced": "主证据最大，解释贴近证据，预留约三分之一连贯静区，避免等权卡片。",
    "compact": "按阅读顺序紧凑对齐，保留组间空隙和页边距；用字重代替多层底框。"
}


def compile_pages(slides, whitespace, sample_id=None):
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
    return {"schema_version": 2, "layouts": layouts, "pages": pages, "whitespace": whitespace,
            "comparison_content_id": sample_id}


def from_file(path, whitespace, sample_id):
    path = Path(path).resolve()
    raw = path.read_bytes()
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("schema_version") != 1 or data.get("status") == "draft":
        raise ValueError("expected reviewed outline schema_version 1")
    plan = compile_pages(data.get("slides"), whitespace, sample_id)
    plan["outline"] = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}
    return plan


def check(plan, ledger=None):
    if not isinstance(plan, dict) or not isinstance(plan.get("outline"), dict):
        raise ValueError("missing layout plan or outline binding")
    path = Path(plan["outline"]["path"])
    if not path.is_absolute() or (ledger and path.resolve() != Path(ledger).resolve()):
        raise ValueError("layout plan must bind the current absolute outline")
    expected = from_file(path, plan["whitespace"], plan["comparison_content_id"])
    if plan.get("schema_version") == 1:
        # Verify old plans exactly, but never forward these design notes to imagegen.
        expected["schema_version"] = 1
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
    parser.add_argument("--whitespace", choices=SPACE, default="balanced")
    parser.add_argument("--sample-id")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = from_file(args.outline, args.whitespace, args.sample_id)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(plan, target, ensure_ascii=False, indent=2)
    print(f"{len(plan['pages'])} pages, {len(plan['layouts'])} layouts: " + ", ".join(plan["layouts"]))
