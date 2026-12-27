"""Review lecture density on existing local OCR boxes, never estimated point sizes."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from statistics import median

from local_runtime import recognize_image, sha256
from slide_defaults import dense_academic, lecture_detail


def inspect(slide, blocks):
    """Several independent rows, not a big number, a multiline heading or one diagram label."""
    def clean(t):
        return re.sub(r"\s+", "", t).lstrip("•·▪●-") if isinstance(t,str) else ""
    # Associate a repeated OCR sentence with its source even when ÷ was read
    # as a dash. Never send this loose key back to the copy or math verifier.
    def prose_key(t):
        return re.sub(r"[÷−–\-]", "", t)
    source = Counter()
    for key in ("title", "subtitle", "body_copy", "body", "copy", "required_text",
                "table_text", "chart_text", "footer", "source_footer"):
        raw = slide.get(key)
        for v in raw if isinstance(raw, list) else [raw]:
            if isinstance(v, str):
                source.update(prose_key(clean(line)) for line in v.splitlines())
    seen, candidates, title = Counter(), [], 0
    for block in blocks:
        t = clean(block.get("text", ""))
        if len(t) >= 16 and len(re.findall(r"[^\W\d_]", t)) >= 10:
            seen[t] += 1
        box = block.get("box_normalized_bottom_left")
        if not box or len(box) != 4 or len(t) < 4:
            continue
        _, y, width, height = box
        center = 1 - y - height / 2
        if center < .23 and t.rstrip("/／") == clean(slide.get("title", "")):
            title = max(title, height)
        elif .20 <= center <= .83 and .008 < height < .20 and width >= .12:
            # Two large prose lines can fill a whole page. Do not treat sparse
            # numeric labels, isolated symbols or two short keys as paragraphs.
            prose = width >= .32 and len(re.findall(r"[^\W\d_]", t)) >= 6
            candidates.append((center, height, prose))

    # Equal weight per baseline even when OCR splits tables into many cells.
    rows = []
    for center, height, prose in sorted(candidates):
        if rows and center - rows[-1][0] < .023:
            rows[-1][1].append(height)
            rows[-1][2] |= prose
        else:
            rows.append([center, [height], prose])
    heights = [median(row) for _, row, _ in rows]
    body = median(heights) if heights else 0
    issues = []
    two_large_lines = len(rows) == 2 and min(heights) > .085 and all(r[2] for r in rows)
    if two_large_lines or (len(heights) >= 3 and body > .072 and sum(h > .065 for h in heights) >= 3):
        issues.append("正文多行过大，收回字阶，先核对能否改为同口径对比、步骤或案例。")
    if title > .115 and body > .06:
        issues.append("标题压过正文，检查单行标题与图表空间。")
    if any(n > 1 and source[prose_key(t)] == 1 for t,n in seen.items()):
        issues.append("成图疑似重复整句，回查正文和脚注。")
    return {"body_rows":len(rows), "body_box_ratio":round(body,4), "title_box_ratio":round(title,4),
            "issues":issues, "manual_review":len(rows)<3}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ledger", type=Path)
    cli.add_argument("id")
    cli.add_argument("image", type=Path)
    opt = cli.parse_args()
    doc = json.loads(opt.ledger.read_bytes())
    page, = [s for s in doc["slides"] if s["id"] == opt.id]
    if not dense_academic(doc) or not lecture_detail(page):
        print("not a detailed academic content page")
    else:
        report = inspect(page, recognize_image(opt.image).get("blocks", []))
        print(json.dumps(dict(report, sha256=sha256(opt.image)), ensure_ascii=False))
        raise SystemExit(1 if report["issues"] else 0)
