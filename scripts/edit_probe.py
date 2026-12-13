#!/usr/bin/env python3
"""Probe one text edit and one group move per selected slide. Not delivery QA."""
import argparse
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path

from PIL import Image, ImageChops
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE as Shape
from pptx.util import Pt

from local_runtime import render_pages, sha256
from offline_prepare import binding, check_binding


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON field")
    return obj


def read_plan(path, count):
    plan = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    if (not isinstance(plan, dict) or set(plan) != {"schema_version", "pages"}
            or type(plan["schema_version"]) is not int or plan["schema_version"] != 1
            or not isinstance(plan["pages"], list) or not plan["pages"]):
        raise ValueError("expected schema_version 1 and a nonempty pages array")
    selected = set()
    for op in plan["pages"]:
        if not isinstance(op, dict) or set(op) - {"page", "group", "shape_id", "old", "new", "dx_pt", "dy_pt"}:
            raise ValueError("invalid operation or unknown field")
        page = op.get("page")
        if type(page) is not int or not 1 <= page <= count or page in selected:
            raise ValueError(f"invalid or repeated page: {page}")
        selected.add(page)
        if "shape_id" in op and (type(op["shape_id"]) is not int or op["shape_id"] < 1):
            raise ValueError(f"page {page}: expected a positive shape_id")
        if any(not isinstance(op.get(k), str) or not op[k].strip() for k in ("group", "old", "new")):
            raise ValueError(f"page {page}: group, old and new must be nonempty strings")
        delta = [op.get(k, 0) for k in ("dx_pt", "dy_pt")]
        if any(type(d) not in (float, int) or not math.isfinite(d) for d in delta):
            raise ValueError(f"page {page}: offsets must be finite numbers")
        if op["old"] == op["new"] or not any(Pt(d) for d in delta):
            raise ValueError(f"page {page}: both text and position must change")
    return plan["pages"]


def walk(parent):
    for obj in parent.shapes:
        yield obj
        if obj.shape_type == Shape.GROUP:
            yield from walk(obj)


def locate(book, op):
    slide = book.slides[op["page"] - 1]
    ids = [obj.shape_id for obj in walk(slide)]
    groups = [g for g in slide.shapes if g.shape_type == Shape.GROUP and g.name == op["group"]]
    if len(set(ids)) != len(ids) or len(groups) != 1:
        raise ValueError(f"page {op['page']}: duplicate shape IDs or missing/ambiguous top-level group")
    return groups[0]


def edit_text(group, op):
    old = op["old"]
    boxes = [s for s in walk(group) if s.has_text_frame and old in s.text
             and ("shape_id" not in op or s.shape_id == op["shape_id"])]
    if len(boxes) != 1 or boxes[0].text.find(old) != boxes[0].text.rfind(old):
        raise ValueError(f"page {op['page']}: expected exactly one occurrence in the selected group/shape")
    box = boxes[0]
    runs = [r for p in box.text_frame.paragraphs for r in p.runs if old in r.text]
    if len(runs) != 1:
        raise ValueError(f"page {op['page']}: choose text within one ordinary run")
    before = box.text
    runs[0].text = runs[0].text.replace(old, op["new"], 1)
    if box.text != before.replace(old, op["new"], 1):
        raise ValueError("unexpected edit result")
    return {**op, "shape_id": box.shape_id, "before": before, "after": box.text,
            "from_emu": [group.left, group.top],
            "to_emu": [group.left + Pt(op.get("dx_pt", 0)), group.top + Pt(op.get("dy_pt", 0))]}


def members(group):
    return [dict(id=s.shape_id, name=s.name, type=s.shape_type.name,
                 box_emu=[s.left, s.top, s.width, s.height], text=getattr(s, "text", None),
                 picture_sha256=hashlib.sha256(s.image.blob).hexdigest()
                 if s.shape_type == Shape.PICTURE else None) for s in walk(group)]


def save_reopen(book, path, tests, position):
    book.save(path)
    reopened = Presentation(path)
    if len(book.slides) != len(reopened.slides):
        raise ValueError("slide count changed")
    for info in tests:
        group = locate(reopened, info)
        if (group.shape_id != info["group_id"] or [group.left, group.top] != info[position]
                or members(group) != info["members"]):
            raise ValueError(f"page {info['page']}: saved group, text or member mismatch")
    return reopened


def evidence(dest, page, renders):
    result = {}
    original = previous = None
    for stage, pages in renders.items():
        target = dest / f"{page:03}-{stage}.png"
        shutil.copyfile(pages[page - 1], target)
        with Image.open(target) as image:
            current = image.convert("RGB")
        result[stage] = binding(target)
        if original is None:
            original = current
        else:
            if current.size != previous.size:
                raise ValueError(f"page {page}: render dimensions changed")
            if stage == "move" and current == original:
                raise ValueError(f"page {page}: no visible net change")
            diff = ImageChops.difference(previous, current)
            bbox = diff.getbbox()
            if not bbox:
                raise ValueError(f"page {page}: no visible {stage} change")
            delta = dest / f"{page:03}-{stage}-diff.png"
            diff.save(delta)
            result[stage + "_diff"] = {**binding(delta), "bbox_px": bbox}
        previous = current
    return result


def probe(source, plan, dest):
    source, plan = source.expanduser().resolve(), plan.expanduser().resolve()
    if source.suffix.lower() != ".pptx":
        raise ValueError("expected a .pptx input")
    report = dict(schema_version=1, tool="ppt-gen.edit-probe", diagnostic_only=True,
                  input=binding(source), plan=binding(plan), pages=[])
    book = Presentation(source)
    count = len(book.slides)
    tests = report["pages"]
    for op in read_plan(plan, count):
        group = locate(book, op)
        expected = members(group)
        if not any(m["picture_sha256"] for m in expected):
            raise ValueError(f"page {op['page']}: group must include an embedded picture")
        info = edit_text(group, op)
        target = next(m for m in expected if m["id"] == info["shape_id"])
        target["text"] = info["after"]
        info.update(group_id=group.shape_id, members=expected)
        tests.append(info)

    dest = dest.expanduser()
    dest.mkdir(parents=True, mode=0o700)
    text_only, moved = dest / "text-only.pptx", dest / "probe.pptx"
    book = save_reopen(book, text_only, tests, "from_emu")
    for info in tests:
        group = locate(book, info)
        group.left, group.top = info["to_emu"]
    save_reopen(book, moved, tests, "to_emu")
    report.update(text_only=binding(text_only), probe=binding(moved), reopened=True)

    # Never let the renderer open the source in its original directory.
    with tempfile.TemporaryDirectory() as tmp:
        original = Path(tmp) / "original.pptx"
        shutil.copyfile(source, original)
        if sha256(original) != report["input"]["sha256"]:
            raise ValueError("source changed during probe")
        renders = {"original": render_pages(original), "text": render_pages(text_only.resolve()),
                   "move": render_pages(moved.resolve())}
        if any(not pages or len(pages) != count for pages in renders.values()):
            raise ValueError("incomplete render; check LibreOffice, pdftoppm and slide count")
        for info in tests:
            info["renders"] = evidence(dest, info["page"], renders)
    for key in ("input", "plan", "text_only", "probe"):
        check_binding(report[key])
    path = dest / "edit-probe.json"
    with path.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return path


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path, help="versioned editable PPTX (read only)")
    cli.add_argument("plan", type=Path, help="operation JSON; see references/semantic-objects.md")
    cli.add_argument("dest", type=Path, help="new evidence directory, must not exist")
    args = cli.parse_args()
    try:
        print(probe(args.source, args.plan, args.dest))
    except (ValueError, OSError) as error:
        cli.error(str(error))
