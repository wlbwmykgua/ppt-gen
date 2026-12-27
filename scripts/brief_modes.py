"""Offline planning defaults. Personal profiles are opt-in and never contain project content."""
import argparse
import json
from itertools import accumulate
from pathlib import Path
from artifact_contracts import STAGES, DELIVERABLE_STAGE
from layout_plan import SPACE, LEGACY, compile_pages
from slide_defaults import DENSITIES, SCENES, design_mode, is_content, resolve
from story_review import review

DEFAULT_QUALITY = "standard"
OUTLINE_MODES = ("preserve", "smart", "rebuild")
OPTIONS = {"quality":("quick","standard","premium"),"density":DENSITIES,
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
    required.update(DELIVERABLE_STAGE.get(f) for f in files)
    # QA is an acceptance step, not a request for every later output.
    if "qa-package" in targets and files:
        producers = [s for s in targets if s in required and s!="qa-package"]
        if producers:
            targets = targets[:targets.index(producers[-1])+1] + ["qa-package"]
        if "editable-deck" not in required and "speaker-notes" in targets:
            targets = [s for s in targets if s!="editable-deck"]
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


def preview_load(slide):
    """Select a real stress test, not the first page with any number or long source path."""
    copy = [v for k in ("body_copy","required_text","table_text","chart_text","labels","subtitle")
            for v in (slide.get(k) if isinstance(slide.get(k),list) else [slide.get(k)]) if isinstance(v,str)]
    groups=max(len(slide.get("modules") or []),sum(len(v.splitlines()) for v in copy))
    structured=any(slide.get(k) for k in ("data","table","chart_or_table_data","table_text","chart_text"))
    return (not slide.get("appendix"), is_content(slide), groups + int(structured),
            sum(map(len,copy)), structured)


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
    choices = {"quality":DEFAULT_QUALITY, "fidelity":"faithful",
               **profile(defaults or {}), **profile(data.get("options",{}))}
    scene, density, whitespace = resolve(data, defaults)
    choices.update(profile({"density":density, "whitespace":whitespace}))
    choices.setdefault("teacher_review", "on" if scene in ("course", "research") else "off")
    if data.get("reconstruction") and "fidelity" not in data.get("options",{}):
        choices["fidelity"]="faithful"
    skip = data.get("fixed_design") or data.get("reconstruction") and choices["fidelity"]=="faithful"
    quality = choices["quality"]
    start, stop = data.get("start_at","brief"), data.get("stop_after","qa-package")
    files = data.get("deliverables",[])
    if not isinstance(files,list) or any(not isinstance(f,str) or f not in DELIVERABLE_STAGE for f in files):
        raise ValueError("deliverables must list supported file roles")
    end = "outline" if stop=="slide-prompts" else stop
    if start not in STAGES or end not in STAGES or STAGES.index(start)>STAGES.index(end):
        raise ValueError("invalid start_at or stop_after")
    span = STAGES[STAGES.index(start):STAGES.index(end)+1]
    chosen = data.get("targets")
    if chosen is None and "deck-revision" not in (start,end):
        span = [s for s in span if s!="deck-revision"]
    if chosen is not None and (not isinstance(chosen,list) or not chosen or any(s not in span for s in chosen)):
        raise ValueError("targets must be a nonempty list inside start_at and stop_after")
    route = chosen or filter_targets(span,quality,files,(start,end,*pauses))
    if any(s not in route for s in pauses) or any(DELIVERABLE_STAGE[f] not in route for f in files):
        raise ValueError("deliverables and review stops must be inside the requested route")
    count = 0 if skip else {"quick":0,"standard":2,"premium":3}[quality]
    if data.get("request_previews"):
        count = max(2,count)
    elif data.get("request_previews") is False:
        count = 0
    if "preview_count" in data:
        count = data["preview_count"]
        if type(count) != int or count not in (2,3):
            raise ValueError("choose two or three previews")
    wants_style = "style-options" in (start,end,*files,*pauses,*(data.get("targets") or []))
    if data.get("request_previews") is False and (wants_style or "preview_count" in data):
        raise ValueError("cannot skip previews and request a style choice")
    if wants_style:
        count = count or 2
    if "style-options" not in route:
        explicit = data.get("request_previews") or "preview_count" in data
        if wants_style or (explicit and ("style-options" not in span or chosen
                              or not {"template","image-deck","editable-deck"}.intersection(route))):
            raise ValueError("style review outside requested route")
        if not explicit:
            count = 0
    # Pass this resolved route to init/retarget. A quality preset alone cannot
    # express a fixed design or an explicit preview request in quick mode.
    route = [s for s in span if (count if s=="style-options" else s in route)]
    preview_only = not {"template","image-deck","editable-deck"}.intersection(route)
    specimens = data.get("request_overview") or "template-overview" in files or (
        not skip and quality=="premium" and "template" in route)
    if preview_only:
        specimens = False
    pages = data.get("slides",[])
    ids = [s["id"] for s in pages]
    if len(ids)!=len(set(ids)):
        raise ValueError("duplicate slide id")
    preferred = data.get("preview_ids")
    pool = [s for s in pages if s["id"] in preferred] if isinstance(preferred, list) else pages
    hardest = max(pool or pages, key=preview_load, default={})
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
    if (not isinstance(rubric,list) or not all(isinstance(v,str) and v.strip() for v in rubric)
            or len(rubric) != len(set(rubric))):
        raise ValueError("rubric must list real criterion IDs")
    for s in pages:
        assigned = s.get("rubric_ids", [])
        if not isinstance(assigned, list) or not all(isinstance(v,str) and v.strip() for v in assigned):
            raise ValueError(f"{s['id']}: rubric_ids must be a list of criterion IDs")
    coverage = {k:[s["id"] for s in pages if k in s.get("rubric_ids",[])] for k in rubric}
    result = {**choices, "scene":scene, "design_mode":design_mode(data, scene), "outline_mode":mode,
              "run_mode":run_mode, "pause_after":pauses, "brief_status":brief, "targets":route,
              "awaiting_brief":brief not in ("confirmed", "delegated"),
              "style_decision":("none" if not count else "preview-only" if preview_only
                                else "automatic" if run_mode == "continuous" else "ask-user"),
              "story":data.get("story") or ("保留原页序和原文" if mode == "preserve" else SCENES[scene][1]),
              "previews":count,"preview":preview,"layouts":layouts,
              "layout_status":status, "layout_ids":roles,
              "sample":sample, "coverage":coverage,
              "uncovered":[k for k,v in coverage.items() if not v],
              "verify_story":[s["id"] for s in pages if not all(s.get(k) for k in ("purpose","question","evidence"))]}
    result["story_review"] = review(pages, scene, data.get("brief", ""),
        detailed=result["design_mode"] == "academic" and density in ("rich", "reading"))
    if pages and "source_page_count" in data:
        result.update(source_map(data, pages, mode))
    if data.get("seconds") is not None:
        secs,demo,buffer = (data.get(k,0) for k in ("seconds","demo_seconds","reserve_seconds"))
        if any(type(t)!=int or t<0 for t in (secs,demo,buffer)) or secs<=demo+buffer:
            raise ValueError("invalid time budget")
        result["spoken_budget_seconds"]=secs-demo-buffer
    names = data.get("speakers",[])
    if data.get("demo_page") is not None:
        n = data["demo_page"]
        if (type(n)!=int or n<1 or not data.get("demo_seconds")
                or (pages and (n>len(pages) or pages[n-1].get("appendix") and not pages[n-1].get("target_seconds")))):
            raise ValueError("demo_page must be a speaking page with a demonstration budget")
        result["demo_page"] = n
    if names and pages:
        spoken = [p for p in pages if not p.get("appendix") or p.get("target_seconds", 0)]
        if (not isinstance(names, list) or not all(isinstance(s,str) and s.strip() for s in names)
                or len(names)>len(spoken) or len(set(names))!=len(names)):
            raise ValueError("use distinct speakers and plan at least one page per speaker")
        # Keep consecutive sections. Use time only when every main page has a budget.
        weights = [p.get("target_seconds") for p in spoken]
        if any(p.get("speaker") and p["speaker"] not in names for p in spoken):
            raise ValueError("a slide names a speaker not in the brief")
        if not all(type(t) in (int,float) and 0<t<=86400 for t in weights):
            weights = [1]*len(spoken)
        # Reserve actual page assignments first. Split only the unassigned time.
        locked = dict.fromkeys(names,0)
        free = []
        for slide,weight in zip(spoken,weights):
            if slide.get("speaker"):
                locked[slide["speaker"]] += weight
            else:
                free.append(weight)
        if len(free) < sum(t==0 for t in locked.values()):
            raise ValueError("fixed pages leave a speaker without a turn; confirm the assignment")
        elapsed = list(accumulate(free,initial=0))
        start = 0
        turns = []
        for index,name in enumerate(names):
            remaining = names[index:]
            available = elapsed[-1]-elapsed[start]
            goal = elapsed[start]+(available+sum(locked[n] for n in remaining))/len(remaining)-locked[name]
            low = start + (locked[name]==0)
            high = len(free)-sum(locked[n]==0 for n in remaining[1:])
            end = min(range(low,high+1),key=lambda j:(abs(elapsed[j]-goal),j if locked[name] else -j))
            turns.extend([name]*(end-start))
            start = end
        it = iter(turns)
        result["suggested_speakers"] = {s["id"]:s.get("speaker") or next(it) for s in spoken}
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
