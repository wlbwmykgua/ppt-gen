"""Compile only approved on-slide copy into short single-slide prompts. No API calls."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import layout_plan

SPACE = {"airy": "多留白", "balanced": "适当留白", "compact": "紧凑清晰"}
SCENES = {"pitch": "产品路演", "course": "课堂汇报", "analysis": "数据分析",
          "work": "工作汇报", "research": "学术报告", "portrait": "人物介绍"}


def _lines(value):
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value):
        return value
    raise ValueError("supply exact on-screen text as a string or list of strings")


def screen_copy(slide):
    if "body_copy" not in slide or not ("footer" in slide or "source_footer" in slide):
        raise ValueError("review the copy; use body_copy: [] or footer: \"\" when empty")
    lines = []
    for key in ("title", "subtitle", "body_copy", "labels", "chart_text", "table_text",
                "required_text", "footer", "source_footer"):
        if key in slide:
            if key in ("footer", "source_footer") and slide[key] is None:
                continue  # explicit no-footer in older reviewed ledgers
            if key == "source_footer" and slide.get("footer") == slide[key]:
                continue
            lines.extend(_lines(slide[key]))
    if any(slide.get(k) for k in ("data", "chart_or_table_data", "table", "chart")) and not (
            slide.get("chart_text") or slide.get("table_text")):
        raise ValueError("supply approved chart_text or table_text, not raw data or asset paths")
    copy = "\n".join(lines)
    for key in ("critical_fields", "names", "dates", "numbers", "units", "body", "copy"):
        for field in _lines(slide.get(key, [])):
            prefix = r"(?<![\d.])" if field[0].isdigit() else ""
            suffix = r"(?!\d|\.\d)" if field[-1].isdigit() else ""
            if not re.search(prefix + re.escape(field) + suffix, copy):
                raise ValueError(f"slide {slide['page']}: reconcile {key} with visible text: {field}")
    return copy


def compile_prompts(plan, style="", sample_only=False, context=None):
    layout_plan.check(plan)
    raw = Path(plan["outline"]["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != plan["outline"]["sha256"]:
        raise ValueError("outline changed; rerun layout planning")
    deck = json.loads(raw)
    if sample_only and not plan["comparison_content_id"]:
        raise ValueError("choose a comparison slide with layout_plan.py --sample-id")
    if context is None:
        context = "中文" + SCENES.get(deck.get("scene"), "")
    if not context.strip() or any(len(x.splitlines()) > 1 or "\n" in x or "\r" in x
                                  for x in (style, context)):
        raise ValueError("use a one-line context and optional style phrase")
    prompts = []
    for slide, page in zip(deck["slides"], plan["pages"]):
        if sample_only and page["id"] != plan["comparison_content_id"]:
            continue
        kind = {"cover": "封面", "content": "内页", "closing": "结束页",
                "appendix": "备查页", "slide": ""}[slide.get("prompt_role", "slide")]
        direction = "，".join(v for v in (style.strip(), SPACE[page["whitespace"]]) if v)
        prompt = f"设计一张16:9{context.strip()}PPT{kind}，{direction}。只用以下文字：\n{screen_copy(slide)}"
        prompts.append({"page": page["page"], "id": page["id"], "prompt": prompt})
    return prompts


def handout(prompts):
    return "# 逐页生图提示词\n\n" + "\n\n".join(
        f"## 第 {n} 页\n\n```text\n{prompt}\n```" for n, prompt in enumerate(prompts, 1)
    ) + "\n"


def verify_handout(text, slides):
    """Validate page order and exact screen text without requesting internal speaker cues."""
    if not slides or not text:
        raise ValueError("prompt outline requires the slide-copy ledger and the compiled Markdown")
    headers = re.findall(r"^```text\n(设计一张16:9[^\n]+PPT[^\n]*。只用以下文字：)\n", text, re.M)
    if len(headers) != len(slides):
        raise ValueError("prompt count or header mismatch")
    expected = handout([h + "\n" + screen_copy(s) for h, s in zip(headers, slides)])
    if text != expected:
        raise ValueError("prompt handout changed page order or approved text")


def export(plan, output, handout_only=False, **options):
    entries = compile_prompts(plan, **options)
    if handout_only:
        if options.get("sample_only"):
            raise ValueError("a prompt handout must cover all pages")
        text = handout([e["prompt"] for e in entries])
        output.mkdir(parents=True, exist_ok=False)
        (output / "prompts.md").write_text(text, encoding="utf-8")
        return entries
    output.mkdir(parents=True, exist_ok=False)
    for record in entries:
        path = output / f"{record['page']:03}.txt"
        raw = record.pop("prompt").encode("utf-8")
        path.write_bytes(raw)
        record.update(prompt_file=str(path.resolve()), prompt_sha256=hashlib.sha256(raw).hexdigest())
    (output / "index.json").write_text(json.dumps(
        {"schema_version": 1, "outline": plan["outline"], "pages": entries},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return entries


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("--out-dir", type=Path, required=True)
    cli.add_argument("--style", default="", help="optional short art direction without positioning instructions")
    cli.add_argument("--context", help="language and occasion, e.g. 中文产品路演")
    cli.add_argument("--sample-only", action="store_true")
    cli.add_argument("--handout-only", action="store_true", help="output a single prompts.md as the outline deliverable")
    args = cli.parse_args()
    try:
        entries = export(json.loads(args.plan.read_text(encoding="utf-8")), args.out_dir,
                         style=args.style, sample_only=args.sample_only, context=args.context,
                         handout_only=args.handout_only)
    except (KeyError, ValueError, OSError, TypeError) as exc:
        cli.error(str(exc))
    filename = "prompts.md" if args.handout_only else "index.json"
    print(f"{len(entries)} prompt(s): {args.out_dir / filename}")
