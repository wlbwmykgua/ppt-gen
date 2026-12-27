"""Compile a template board prompt or short per-slide prompts from approved copy. No API calls."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import layout_plan
import real_assets
from content_review import contains
from slide_defaults import is_content, lecture_detail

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
            if not contains(copy, field):
                raise ValueError(f"slide {slide['page']}: reconcile {key} with visible text: {field}")
    return copy


def grouped_copy(slide, copy):
    """Regroup an explicitly reviewed simple table without losing any cell or heading."""
    lines = _lines(slide.get("table_text", []))
    block = "\n".join(lines)
    rows = [[cell.strip() for cell in line.split("|")] for line in block.splitlines()]
    if (len(rows) < 2 or len(rows[0]) < 2 or copy.count(block) != 1
            or any(len(row) != len(rows[0]) or not all(row) for row in rows)):
        raise ValueError("group_rows needs a single complete, rectangular pipe table with headers")
    groups = ["\n".join(f"{label}  {value}" for label, value in zip(rows[0], row))
              for row in rows[1:]]
    return copy.replace(block, "\n\n".join(groups))


def table_required(slide):
    return bool(slide.get("table")) or "table" in (
        slide.get("preview_role"), slide.get("visual_type"), slide["layout"]["id"])


def visual_cue(slide, *, preserve_groups=False, academic=False, redraw=False):
    """Optional reviewed visual relationship; never expose layout notes or infer data."""
    cue = slide.get("visual_cue", "")
    if not isinstance(cue, str) or len(cue) > 48 or any(c in cue for c in "\r\n\t"):
        raise ValueError("visual_cue should be one short, public-facing visual idea")
    cue = cue.strip().rstrip("。")
    if cue:
        check_style(cue)
    plain_table = (slide.get("table_text") and not slide.get("chart_text") and not slide.get("chart")
                   and slide.get("visual_type") not in ("chart", "data-chart"))
    if academic and plain_table:
        if table_required(slide):
            return "保留原表行列和单位，不增图表或派生数字。"
        if redraw:
            # The selected artwork supersedes pre-selection layout hints, not the data.
            return "沿用图1的呈现方式，各组对应不变，只排一次，不派生数字。"
        if slide["layout"]["id"] in ("source-pair", "evidence-trace"):
            return (cue + "。" if cue else "") + "竖线仅分隔字段，不另排表或派生数字。"
    if cue:
        return cue + "。"
    if plain_table:
        if preserve_groups:
            return "保留每组数据对应关系，不增图表或派生数字。"
        return "本页数据只用原表呈现，不增图表或派生数字。"
    return ""


def board_language(deck):
    return deck.get("options", {}).get("language", deck.get("language", "zh"))


def english_label(slide):
    """Keep supplied captions. Never turn private layout IDs or notes into copy."""
    if slide.get("preview_label"):
        return slide["preview_label"]
    if slide.get("appendix") or slide.get("prompt_role") == "appendix":
        return "Appendix"
    role = slide.get("preview_role") or slide.get("visual_type") or slide["layout"]["id"]
    names = {"cover": "Opening", "closing": "Closing", "formula": "Formula",
             "pair": "Comparison", "data-chart": "Chart", "metrics": "Key metrics"}
    return names.get(role, role.capitalize() if role in ROLE_LABELS else "Detail")


def _board_line(slide, index, *, legacy=False, hybrid=False, prior=False, english=False):
    layout = slide["layout"]
    role = slide.get("preview_role") or slide.get("visual_type") or layout["id"]
    label = slide.get("preview_label") or ROLE_LABELS.get(role) or slide.get("section") or (
        "内页" if hybrid else layout["focus"])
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
    if hybrid:
        index = slide["page"]  # Board slot 3 may be page 4 in the talk.
        if not prior:
            # Art notes beside a heading routinely turn into visible subtitles.
            label = english_label(slide) if english else (
                slide.get("preview_label") or {"closing":"收束","appendix":"备查"}.get(role,label))
            sep = "; " if english else "；"
            body = "".join(v+(" " if v.endswith(("。","！","？","；","?","!",".")) else sep)
                           for v in lines[:-1]) + lines[-1]
            return f"{index:02d} {label}｜" + body
        if "preview_cue" in slide:
            cue = visual_cue({"visual_cue": slide["preview_cue"]}).rstrip("。")
            if cue:
                label += f"〔{cue}〕"
    return f"{index:02d} {label}｜" + "；".join(lines)


def board_instructions(spec, *, legacy=False, hybrid=False, prior=False, compact_v5=False, academic=False):
    grid = f"{spec['columns']}列×{spec['rows']}行，{len(spec['page_ids'])}张16:9幻灯片缩略图，"
    if legacy:
        return grid + "同一风格、多种版式，附编号短标签和简洁配色字体说明。只用以下内容，不补数据："
    if hybrid:
        if academic:
            return (grid + "每格精确16:9，完整成稿等比缩小。按内容变换图表、同口径对比、案例推演或公式，"
                    "证据优先，图注清楚，不做宣传海报。页码、页型与配色字体仅在框外。框内仅排｜后原文一次，保留表格脚注：")
        variety = "六页至少四种构图，" if len(spec["page_ids"]) == 6 else ""
        if not prior and not compact_v5:
            return (grid + "每格精确16:9，完整成稿等比缩小。" + variety
                    + "首尾呼应，图解与安静排版交替，不套左文右图。"
                    "页码、页型与配色字体仅在框外。框内仅排｜后原文，保留表格脚注，图中道具无字：")
        if compact_v5:  # Validation only: previously saved v5 boards.
            return (grid + "每格精确16:9，成稿等比缩小。统一字阶配色，" + variety
                    + "场景图点到为止。内页由数据、步骤或对比本身构图，不套左文右图。"
                    "框外只标页码、页型和配色字体。框内仅排｜后原文，含表格和脚注：")
        return (grid + "每格精确16:9，完整成稿等比缩小，保留正文、图表与注释。"
                "配色字阶统一，" + variety + "相邻页变换阅读方式，不重复侧栏插画。"
                "图像用于讲清关系，纯公式或数据页可无插画。框外标页码、短标签和配色字体。"
                "〔〕内是设计提示，不印出。只排以下原文，不补数字：")
    return (grid + "每格精确16:9，像完整成稿等比缩小，保留标题、正文、图表与注释，"
            "不能只放图标或摘要。同一风格、多种版式，画框外附编号短标签及配色字体说明。只用以下内容，不补数据：")


def board_lines(deck, spec, *, legacy=False, hybrid=False, prior=False, localized=True):
    chosen = (s for s in deck["slides"] if s["id"] in spec["page_ids"])
    english = localized and board_language(deck) == "en"
    return [_board_line(s, i, legacy=legacy, hybrid=hybrid, prior=prior, english=english)
            for i, s in enumerate(chosen, 1)]


def check_style(style):
    """Catch common style names before generation. Never scan slide copy for design cues."""
    phrase = re.sub(r"[\s_-]+", "", style.casefold())
    dark = re.search(r"深色|暗色|黑底|暗底|深蓝底|黑蓝|dark", phrase)
    tech = re.search(r"科技|赛博|霓虹|发光面板|hud|neon|cyber|tech", phrase)
    poster = re.search(r"(?:瑞士|swiss).*(?:海报|招贴|国际主义|poster|international)|"
                       r"国际主义(?:风格)?(?:海报|招贴)|internationaltypographicstyle", phrase)
    if (dark and tech) or poster:
        raise ValueError("该方向已从默认选样中排除，请换一种正向风格描述，例如浅底学术期刊或清爽教材图解")


def preview_fallback(slides, *, academic=False):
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
    if academic:
        if tasks & {"formula", "theorem", "derivation", "proof"}:
            return "浅底课程讲义，公式与解读对应"
        if tasks & {"evidence-trace", "source-pair", "pair"}:
            return "学术对读，索引色区分材料，同项对齐，出处随证据"
        if data or "comparison" in tasks:
            return "浅底学术期刊，细线分层，强调色只标关键差异"
        if steps or tasks & {"case", "example", "annotated-example"}:
            return "课堂手记，清晰印刷字，轻笔批注只标关键一步"
        return "浅底课堂讲义，案例与论证并重"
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


def type_direction(plan, deck, slide, *, archived=False):
    """Change type hierarchy, never approved words, artwork or quiet pages."""
    if deck.get("reconstruction") or not is_content(slide):
        return ""
    if deck.get("fixed_design") and deck.get("options", {}).get("fidelity") not in ("polish", "redesign"):
        return ""
    if not archived and plan.get("design_mode") == "academic" and not lecture_detail(slide):
        return ""
    if not archived and plan.get("design_mode") == "academic" and plan.get("density") != "light":
        return "标题单行约占页高5%，正文约3%，脚注小一档，数字随文"
    if plan.get("density") == "rich":
        if archived:  # Exact text is part of a previously bound reference request.
            return ("大学讲义式中小字号，单行标题仅比正文大一档，数字不放大"
                    if plan.get("scene") in ("course", "research") else "适中字号，标题仅比正文大一档，数字不放大")
        if plan.get("scene") in ("course", "research"):
            return "中小字号，层次分明，关键处适度强调，保留推导空间"
        return "适中字号，重点突出，不用巨型数字"
    if plan.get("density") == "light":
        return "演讲式清晰大字，突出核心观点"
    return ""


def academic_direction(slide, *, previous=False):
    role = slide.get("preview_role") or slide.get("visual_type") or slide["layout"]["id"]
    if slide.get("chart_text") or role in ("chart", "data-chart", "metrics"):
        return "图表为主，核准刻度、图例与单位"
    if not previous:
        layout = slide["layout"]["id"]
        if table_required(slide):
            return "原表同列对齐，细线分层，只强调关键差异"
        if layout == "evidence-trace":
            return "双轨对齐，各自沿线追到依据，同组数据只画一次"
        if layout == "source-pair" or role == "pair":
            return "两组材料并排对读，同项对齐，出处随证据"
        if layout == "annotated-example" or role in ("example", "demo", "case"):
            return "案例按条件、过程、结果连读，轻批注只标关键一步"
        if role == "comparison":
            return "同项对齐，只标出改变判断的差异，数据不重复排版"
    if slide.get("table_text") or role in ("table", "comparison", "pair"):
        return "同口径逐项对齐，突出差异"
    if role in ("derivation", "formula", "proof"):
        return "推导与条件相邻，上下标清晰"
    if role in ("case", "example", "demo"):
        return "案例条件、过程与结果连读"
    return "论据与解释相邻，不做宣传海报"


def page_direction(plan, deck, slide, page, *, reference=False, archived=False, previous=False):
    space = page["whitespace"]
    # Do not carry compact lecture typography onto dividers and opening/closing art.
    if (plan.get("density") == "rich" and space == "compact" and not is_content(slide)
            and "whitespace" not in slide["layout"]):
        space = "balanced"
    spacing = "" if reference and space == "balanced" else SPACE[space]
    evidence = ""
    if plan.get("design_mode") == "academic" and not archived:
        evidence = academic_direction(slide, previous=previous) if lecture_detail(slide) else "学术演示，简洁克制"
    return "，".join(v for v in (type_direction(plan, deck, slide, archived=archived), evidence, spacing) if v)


def compile_prompts(plan, style="", sample_only=False, context=None, preview=False, explicit_style=False,
                    repair_tiles=None):
    layout_plan.check(plan)
    raw = Path(plan["outline"]["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != plan["outline"]["sha256"]:
        raise ValueError("outline changed; rerun layout planning")
    deck = json.loads(raw)
    if sample_only and not plan["comparison_content_id"]:
        raise ValueError("choose a comparison slide with layout_plan.py --sample-id")
    if context is None:
        language = board_language(deck)
        context = {"zh": "中文", "en": "英文", "source": "原文语言"}[language] + SCENES.get(
            plan.get("scene", deck.get("scene")), "")
    if not context.strip() or any(len(x.splitlines()) > 1 or "\n" in x or "\r" in x
                                  for x in (style, context)):
        raise ValueError("use a one-line context and optional style phrase")
    if not explicit_style:
        check_style(style)
    if preview:
        academic = plan.get("design_mode") == "academic"
        style = style.strip() or preview_fallback(deck["slides"], academic=academic)
        spec = plan.get("preview")
        if not spec or sample_only:
            raise ValueError("use a current layout plan with --sample-id and --preview alone")
        if spec["format"] == "board":
            ids = spec["page_ids"]
            detailed = lecture_detail if academic else is_content
            interior = next((s for s in deck["slides"] if s["id"] in ids and detailed(s)), None)
            type_cue = type_direction(plan, deck, interior) if interior else ""
            direction = "，".join(v for v in (style.strip(), "内容页" + type_cue if type_cue else "",
                                              SPACE[plan["whitespace"]]) if v)
            title = deck.get("preview_title") or deck.get("deck", {}).get("title") or deck["slides"][0]["title"]
            hybrid = plan["schema_version"] == 5
            header = (f"设计一张16:9{context.strip()}PPT模板总览图「{title}」，{direction}。"
                      + real_assets.board_prompt(deck, spec)
                      + board_instructions(spec, hybrid=hybrid, academic=academic))
            outline = board_lines(deck, spec, hybrid=hybrid)
            return [{"id": "board", "page_ids": ids, "prompt": "\n".join([header, *outline])}]
        sample_only = True
    prompts = []
    for slide, page in zip(deck["slides"], plan["pages"]):
        if repair_tiles is not None and page["id"] not in repair_tiles:
            continue
        if sample_only and page["id"] != plan["comparison_content_id"]:
            continue
        kind = {"cover": "封面", "content": "内页", "closing": "结束页",
                "appendix": "备查页", "slide": ""}[slide.get("prompt_role", "slide")]
        direction = "，".join(v for v in (style.strip(), page_direction(plan, deck, slide, page)) if v)
        copy = screen_copy(slide)
        academic = plan.get("design_mode") == "academic" and lecture_detail(slide)
        cue = "" if preview else visual_cue(slide, academic=academic)
        if repair_tiles is not None:
            review = repair_tiles[page["id"]]
            cue = visual_cue({"visual_cue": review["fix"]})
            if review.get("group_rows"):
                if academic and table_required(slide):
                    raise ValueError("group_rows cannot replace a required academic table")
                copy = grouped_copy(slide, copy)
            if slide.get("table_text") and not slide.get("chart_text"):
                cue += "保留每组数据对应关系，不增图表或派生数字。"
        prompt = f"设计一张16:9{context.strip()}PPT{kind}，{direction}。{cue}{real_assets.prompt(slide)}只用以下文字：\n{copy}"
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


def export(plan, output, handout_only=False, *, style_options=None,
           reference_mode="single", anchors=(), **options):
    if style_options is not None and (handout_only or options.get("preview") or options.get("style")
                                      or options.get("context") or options.get("explicit_style")):
        raise ValueError("keep board, handout and art-direction flags separate from selected references")
    if style_options is None and (anchors or reference_mode != "single"):
        raise ValueError("reference options require --style-options")
    entries = compile_prompts(plan, **options)
    if handout_only:
        if options.get("sample_only") or options.get("preview"):
            raise ValueError("a prompt handout must cover all pages")
        text = handout([e["prompt"] for e in entries])
        output.mkdir(parents=True, exist_ok=False)
        (output / "prompts.md").write_text(text, encoding="utf-8")
        return entries
    index = {"schema_version": 1, "outline": plan["outline"], "pages": entries}
    if style_options is not None:
        import slide_references
        index["style_options"] = slide_references.bind(
            plan, entries, output, Path(style_options), reference_mode, anchors)
    else:
        output.mkdir(parents=True, exist_ok=False)
    for record in entries:
        path = output / ("preview.txt" if options.get("preview") else f"{record['page']:03}.txt")
        raw = record.pop("prompt").encode("utf-8")
        path.write_bytes(raw)
        record.update(prompt_file=str(path.resolve()), prompt_sha256=hashlib.sha256(raw).hexdigest())
    (output / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return entries


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("--out-dir", type=Path, required=True)
    cli.add_argument("--style", default="", help="optional short art direction without positioning instructions")
    cli.add_argument("--explicit-style", action="store_true",
                     help="only when the user explicitly requires an otherwise excluded visual style")
    cli.add_argument("--context", help="language and occasion, e.g. 中文产品路演")
    cli.add_argument("--style-options", type=Path, help="bind to the chosen original artwork for production")
    cli.add_argument("--reference-mode", choices=("single", "paired"), default="single",
                     help="paired adds the original board as style only for pages on that board")
    cli.add_argument("--anchor", action="append", default=[], help="unshown-page-id=sample-id; repeatable")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true", help="one direction: a multi-layout board by default")
    mode.add_argument("--sample-only", action="store_true", help="extract only the anchor page, not a board")
    mode.add_argument("--handout-only", action="store_true", help="output a single prompts.md as the outline deliverable")
    args = cli.parse_args()
    try:
        entries = export(json.loads(args.plan.read_text(encoding="utf-8")), args.out_dir,
                         style=args.style, explicit_style=args.explicit_style,
                         sample_only=args.sample_only, context=args.context,
                         handout_only=args.handout_only, preview=args.preview, style_options=args.style_options,
                         reference_mode=args.reference_mode, anchors=args.anchor)
    except (KeyError, ValueError, OSError, TypeError) as exc:
        cli.error(str(exc))
    filename = "prompts.md" if args.handout_only else "index.json"
    print(f"{len(entries)} prompt(s): {args.out_dir / filename}")
