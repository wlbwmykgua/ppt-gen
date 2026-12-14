"""Offline planning defaults. Personal profiles are opt-in and never contain project content."""
import argparse
import json
import re
from pathlib import Path
from layout_plan import SPACE, LEGACY, compile_pages

SCENES = {
    "course": ("课程|课堂|老师|作业|小组汇报|期末", "评分项 → 课程概念 → 案例证据 → 结论"),
    "research": ("论文|文献|学术|研究方法", "问题 → 方法 → 结果 → 局限"),
    "pitch": ("路演|融资|创业|商业计划", "用户痛点 → 机会与优势 → 单位经济 → 资金用途"),
    "analysis": ("数据分析|调研|回归|统计", "数据口径 → 分析 → 不确定性 → 建议"),
    "portrait": ("人物|生平|歌手|rapper|传记", "代表作 → 经历与转折 → 影响"),
    "work": ("工作汇报|复盘|季度|周报", "结果 → 原因 → 行动 → 需要的决策"),
    "general": (".*", "听众问题 → 证据 → 判断")
}
DEFAULT_QUALITY = "standard"
OUTLINE_MODES = ("preserve", "smart", "rebuild")
OPTIONS = {"quality":("quick","standard","premium"),"density":("light","standard","rich","reading"),
           "fidelity":("faithful","polish","redesign"),"language":("zh","en","source"),
           "preferred_format":("editable","image","ask"),"teacher_review":("on","off"),
           "whitespace":tuple(SPACE)}
PROFILE = Path.home()/".config"/"ppt-gen"/"preferences.json"


def profile(values):
    if not isinstance(values,dict) or any(k not in OPTIONS or v not in OPTIONS[k] for k,v in values.items()):
        raise ValueError("unsupported preference; no free text, source files, account or privacy settings")
    return values


def filter_targets(targets, quality, files, endpoints):
    required = set(endpoints)
    if "template-overview" in files:
        required.add("template")
    if "style-options" in files:
        required.add("style-options")
    skip = {"quick":{"style-options","template"}, "standard":{"template"}, "premium":set()}[quality]
    return [s for s in targets if s not in skip or s in required]


def outline_mode(data):
    """Project-specific editorial authority, never a saved style preference."""
    locked = data.get("outline_locked") or data.get("reconstruction")
    mode = data.get("outline_mode", "preserve" if locked or data.get("provided_outline") else "smart")
    if mode not in OUTLINE_MODES:
        raise ValueError("outline_mode: choose preserve, smart or rebuild")
    if locked and mode != "preserve":
        raise ValueError("locked outlines and reconstruction require preserve; plan a separate authorized outline edit")
    return mode


def source_map(data, pages, mode):
    """Trace a paginated source, including explicit omissions; never infer provenance."""
    count = data["source_page_count"]
    if type(count) is not int or count < 1:
        raise ValueError("source_page_count must be a positive integer")
    mapping = {str(n): [] for n in range(1, count + 1)}
    omitted = data.get("omitted_pages", {})
    if not isinstance(omitted, dict) or any(k not in mapping or not isinstance(v, str) or not v.strip()
                                            for k, v in omitted.items()):
        raise ValueError("omitted_pages requires original page numbers and reasons")
    for i, page in enumerate(pages, 1):
        refs = page.get("source_pages")
        if (not isinstance(refs, list) or any(type(p) is not int or not 1 <= p <= count for p in refs)
                or len(refs) != len(set(refs))):
            raise ValueError(f"slide {i}: invalid or missing source_pages")
        if not refs and not str(page.get("addition_reason") or "").strip():
            raise ValueError(f"slide {i}: explain the new page in addition_reason")
        if mode == "preserve" and refs != [i]:
            raise ValueError("preserve requires the original page order")
        for p in refs:
            mapping[str(p)].append(page["id"])
    missing = {p for p, ids in mapping.items() if not ids}
    if missing != set(omitted) or (mode == "preserve" and missing):
        raise ValueError(f"unmapped source pages must match authorized omissions: {sorted(missing)}")
    return {"source_to_slide_ids":mapping, "omitted_pages":omitted}


def plan(data, defaults=None):
    mode = outline_mode(data)
    run_mode = data.get("run_mode", "guided")
    pauses = data.get("pause_after", [])
    if run_mode not in ("guided","stepwise","continuous") or not isinstance(pauses, list):
        raise ValueError("use a valid run_mode and an array of pause_after stages")
    if run_mode == "continuous" and pauses:
        raise ValueError("explicit review stops require guided or stepwise mode")
    brief = data.get("brief_status","interviewing")
    if brief not in ("interviewing","awaiting_confirmation","confirmed","delegated"):
        raise ValueError("invalid brief_status")
    scene = data.get("scene") or next(k for k,(rx,_) in SCENES.items() if re.search(rx,data.get("brief",""),re.I))
    choices = {"quality":DEFAULT_QUALITY, "density":"rich" if scene in ("course","analysis") else "standard",
               "fidelity":"faithful", "teacher_review":"on" if scene=="course" else "off", "whitespace":"balanced",
               **profile(defaults or {}), **profile(data.get("options",{}))}
    if data.get("reconstruction") and "fidelity" not in data.get("options",{}):
        choices["fidelity"]="faithful"
    skip = data.get("fixed_design") or data.get("reconstruction") and choices["fidelity"]=="faithful"
    quality = choices["quality"]
    count = 0 if skip else {"quick":0,"standard":2,"premium":3}[quality]
    if data.get("request_previews"):
        count = max(2,count)
    elif data.get("request_previews") is False:
        count = 0
    if "preview_count" in data:
        count = data["preview_count"]
        if type(count) != int or count not in (2,3):
            raise ValueError("choose two or three previews")
    if "style-options" in pauses and data.get("request_previews") is False:
        raise ValueError("cannot skip previews and stop for a style choice")
    if data.get("stop_after") == "style-options" or "style-options" in pauses:
        count = count or 2
    specimens = data.get("request_overview") or (not skip and quality=="premium")
    if data.get("stop_after") == "style-options":
        specimens = False
    if data.get("stop_after") in ("brief", "report", "outline", "slide-prompts"):
        count, specimens = 0, False
        if "style-options" in pauses:
            raise ValueError("style review comes after the requested endpoint")
    pages = data.get("slides",[])
    ids = [s["id"] for s in pages]
    if len(ids)!=len(set(ids)):
        raise ValueError("duplicate slide id")
    preferred = data.get("preview_ids")
    pool = [s for s in pages if s["id"] in preferred] if isinstance(preferred, list) else pages
    hardest = max(pool or pages, key=lambda s: (not s.get("appendix"),
                  bool(s.get("data") or s.get("table") or s.get("chart_or_table_data")),
                  len(s.get("modules",[])), len(str(s.get("body_copy","")))), default={})
    sample = (data.get("sample_id") or hardest.get("id")) if count else None
    if sample is not None and sample not in ids:
        raise ValueError("preview id not in outline")
    roles, preview = [], None
    status = "awaiting-outline" if not pages else "needs-layout-review"
    if data.get("legacy_six"):
        roles, status = list(LEGACY), "legacy-six"
    elif skip and not (data.get("request_overview") or count):
        status = "preserve-design"
    elif pages and any("layout" in page for page in pages):
        compiled = compile_pages(pages, choices["whitespace"], sample,
                                 data.get("preview_format", "board"), preferred)
        roles, preview = compiled["layouts"], compiled["preview"]
        status = "planned"
    layouts = len(roles) if specimens else 0
    rubric = data.get("rubric",[])
    if not isinstance(rubric,list) or not all(isinstance(v,str) and v.strip() for v in rubric):
        raise ValueError("rubric must list real criterion IDs")
    coverage = {k:[s["id"] for s in pages if k in s.get("rubric_ids",[])] for k in rubric}
    result = {**choices, "scene":scene, "outline_mode":mode,
              "run_mode":run_mode, "pause_after":pauses, "brief_status":brief,
              "awaiting_brief":brief not in ("confirmed", "delegated"),
              "style_decision":("none" if not count else "preview-only" if data.get("stop_after") == "style-options"
                                else "automatic" if run_mode == "continuous" else "ask-user"),
              "story":data.get("story") or ("保留原页序和原文" if mode == "preserve" else SCENES[scene][1]),
              "previews":count,"preview":preview,"layouts":layouts,
              "layout_status":status, "layout_ids":roles,
              "sample":sample, "coverage":coverage,
              "uncovered":[k for k,v in coverage.items() if not v],
              "verify_story":[s["id"] for s in pages if not all(s.get(k) for k in ("purpose","question","evidence"))]}
    if pages and "source_page_count" in data:
        result.update(source_map(data, pages, mode))
    if data.get("seconds") is not None:
        secs,demo,buffer = (data.get(k,0) for k in ("seconds","demo_seconds","reserve_seconds"))
        if any(type(t)!=int or t<0 for t in (secs,demo,buffer)) or secs<=demo+buffer:
            raise ValueError("invalid time budget")
        result["spoken_budget_seconds"]=secs-demo-buffer
    names = data.get("speakers",[])
    if names and pages:
        if len(names)>len(pages) or len(set(names))!=len(names):
            raise ValueError("use distinct speakers and plan at least one page per speaker")
        result["suggested_speakers"]={v:names[i*len(names)//len(ids)] for i,v in enumerate(ids)}
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("request",type=Path)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--use-profile",action="store_true")
    group.add_argument("--save-profile-with-consent",action="store_true")
    args=cli.parse_args()
    data=json.loads(args.request.read_text(encoding="utf-8"))
    if args.save_profile_with_consent:
        choices=profile(data)
        PROFILE.parent.mkdir(parents=True,exist_ok=True)
        with PROFILE.open("x",encoding="utf-8") as f:
            json.dump(choices,f,ensure_ascii=False,indent=2)
        print(PROFILE)
    else:
        defaults=json.loads(PROFILE.read_text(encoding="utf-8")) if args.use_profile else {}
        print(json.dumps(plan(data,defaults),ensure_ascii=False,indent=2))
