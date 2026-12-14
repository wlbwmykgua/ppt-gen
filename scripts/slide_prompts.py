"""Compile a template board prompt or short per-slide prompts from approved copy. No API calls."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import layout_plan

SPACE = {"airy": "多留白", "balanced": "适当留白", "compact": "紧凑清晰"}
SCENES = {"pitch": "产品路演", "course": "课堂汇报", "analysis": "数据分析",
          "work": "工作汇报", "research": "学术报告", "portrait": "人物介绍"}
ROLE_LABELS = {"cover": "封面", "comparison": "对比", "pair": "双向对比", "case": "案例",
               "scene": "情境", "example": "示例", "metrics": "关键指标", "chart": "图表",
               "data-chart": "数据图表", "table": "表格", "process": "流程", "flow": "流程",
               "pricing": "方案对比", "timeline": "时间线", "tasks": "功能概览", "dialogue": "对话"}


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


def _board_line(slide, index, *, legacy=False):
    layout = slide["layout"]
    role = slide.get("preview_role") or slide.get("visual_type") or layout["id"]
    label = slide.get("preview_label") or ROLE_LABELS.get(role) or slide.get("section") or layout["focus"]
    if not isinstance(label, str) or not label.strip() or len(label.splitlines()) != 1:
        raise ValueError("use a short preview_label")
    lines = screen_copy(slide).splitlines()
    if "preview_copy" in slide:
        excerpt = _lines(slide["preview_copy"])
        if any(line not in lines for line in excerpt):
            raise ValueError("preview_copy must use complete lines from the approved slide")
        if legacy:  # Only for validating saved v3 boards, never for new generation.
            keep = [slide["title"], slide.get("footer"), slide.get("source_footer"), *excerpt]
            lines = [line for line in lines if line in keep or line in slide["title"].splitlines()]
    if not legacy and not any(_lines(slide.get(k, [])) for k in
                              ("body_copy", "chart_text", "table_text", "required_text")):
        if role not in ("cover", "section", "closing") and slide.get("prompt_role") not in ("cover", "closing"):
            raise ValueError(f"slide {slide['page']}: supply complete on-slide copy or choose another preview page")
    return f"{index:02d} {label}｜" + "；".join(lines)


def board_instructions(spec, *, legacy=False):
    grid = f"{spec['columns']}列×{spec['rows']}行，{len(spec['page_ids'])}张16:9幻灯片缩略图，"
    if legacy:
        return grid + "同一风格、多种版式，附编号短标签和简洁配色字体说明。只用以下内容，不补数据："
    return (grid + "每格精确16:9，像完整成稿等比缩小，保留标题、正文、图表与注释，"
            "不能只放图标或摘要。同一风格、多种版式，画框外附编号短标签及配色字体说明。只用以下内容，不补数据：")


def board_lines(deck, spec, *, legacy=False):
    chosen = (s for s in deck["slides"] if s["id"] in spec["page_ids"])
    return [_board_line(s, i, legacy=legacy) for i, s in enumerate(chosen, 1)]


def check_style(style):
    """Catch common style names before generation. Never scan slide copy for design cues."""
    phrase = re.sub(r"[\s_-]+", "", style.casefold())
    dark = re.search(r"深色|暗色|黑底|暗底|深蓝底|黑蓝|dark", phrase)
    tech = re.search(r"科技|赛博|霓虹|发光面板|hud|neon|cyber|tech", phrase)
    poster = re.search(r"(?:瑞士|swiss).*(?:海报|招贴|国际主义|poster|international)|"
                       r"国际主义(?:风格)?(?:海报|招贴)|internationaltypographicstyle", phrase)
    if (dark and tech) or poster:
        raise ValueError("该方向已从默认选样中排除，请换一种正向风格描述，例如浅底学术期刊或清爽教材图解")


def preview_fallback(slides):
    """A light, content-aware fallback for callers without a curated --style."""
    # Use reviewed reading tasks, never words in titles or untrusted source text.
    tasks = set()
    for slide in slides:
        if slide.get("appendix"):
            continue
        roles = (slide.get("preview_role"), slide.get("visual_type"), slide["layout"]["id"])
        tasks.update(role for role in roles if isinstance(role, str))
        if slide.get("table_text") or slide.get("chart_text"):
            tasks.add("chart")
    data = tasks & {"chart", "data-chart", "table", "metrics", "pricing"}
    story = tasks & {"case", "scene", "story", "dialogue", "portrait"}
    steps = tasks & {"flow", "process", "derivation", "algorithm", "demo"}
    if data and steps:
        return "浅底教材图解，步骤与数据对照清晰"
    if data and story:
        return "浅底专题编辑，情境叙事与精炼图表"
    if data:
        return "浅底数据编辑，直接标数与清楚图注"
    if steps:
        return "浅底分步图解，轻线条与简明批注"
    if story:
        return "浅底故事板，连贯场景与人物线索"
    return "浅底、清晰字阶、克制用色"


def compile_prompts(plan, style="", sample_only=False, context=None, preview=False, explicit_style=False):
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
    if not explicit_style:
        check_style(style)
    if preview:
        style = style.strip() or preview_fallback(deck["slides"])
        spec = plan.get("preview")
        if not spec or sample_only:
            raise ValueError("use a current layout plan with --sample-id and --preview alone")
        if spec["format"] == "board":
            ids = spec["page_ids"]
            direction = "，".join(v for v in (style.strip(), SPACE[plan["whitespace"]]) if v)
            title = deck.get("preview_title") or deck.get("deck", {}).get("title") or deck["slides"][0]["title"]
            header = f"设计一张16:9{context.strip()}PPT模板总览图「{title}」，{direction}。" + board_instructions(spec)
            outline = board_lines(deck, spec)
            return [{"id": "board", "page_ids": ids, "prompt": "\n".join([header, *outline])}]
        sample_only = True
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
        if options.get("sample_only") or options.get("preview"):
            raise ValueError("a prompt handout must cover all pages")
        text = handout([e["prompt"] for e in entries])
        output.mkdir(parents=True, exist_ok=False)
        (output / "prompts.md").write_text(text, encoding="utf-8")
        return entries
    output.mkdir(parents=True, exist_ok=False)
    for record in entries:
        path = output / ("preview.txt" if options.get("preview") else f"{record['page']:03}.txt")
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
    cli.add_argument("--explicit-style", action="store_true",
                     help="only when the user explicitly requires an otherwise excluded visual style")
    cli.add_argument("--context", help="language and occasion, e.g. 中文产品路演")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true", help="one direction: a multi-layout board by default")
    mode.add_argument("--sample-only", action="store_true", help="extract only the anchor page, not a board")
    mode.add_argument("--handout-only", action="store_true", help="output a single prompts.md as the outline deliverable")
    args = cli.parse_args()
    try:
        entries = export(json.loads(args.plan.read_text(encoding="utf-8")), args.out_dir,
                         style=args.style, explicit_style=args.explicit_style,
                         sample_only=args.sample_only, context=args.context,
                         handout_only=args.handout_only, preview=args.preview)
    except (KeyError, ValueError, OSError, TypeError) as exc:
        cli.error(str(exc))
    filename = "prompts.md" if args.handout_only else "index.json"
    print(f"{len(entries)} prompt(s): {args.out_dir / filename}")
