"""Scene and density defaults shared by brief planning and slide layout."""
import re

SCENES = {
    "course": ("课程|课堂|老师|作业|小组汇报|期末|项目答辩|毕业答辩|课题答辩|classroom|class presentation|project defen[cs]e", "评分项 → 课程概念 → 案例证据 → 结论"),
    "research": ("论文|文献|学术|研究方法|paper presentation|thesis defen[cs]e", "问题 → 方法 → 结果 → 局限"),
    "pitch": ("路演|融资|创业|商业计划", "用户痛点 → 机会与优势 → 单位经济 → 资金用途"),
    "analysis": ("数据分析|调研|回归|统计", "数据口径 → 分析 → 不确定性 → 建议"),
    "portrait": ("人物|生平|歌手|rapper|传记", "代表作 → 经历与转折 → 影响"),
    "work": ("工作汇报|复盘|季度|周报", "结果 → 原因 → 行动 → 需要的决策"),
    "general": (".*", "听众问题 → 证据 → 判断")
}
DENSITIES = ("light", "standard", "rich", "reading")


def scene_for(data, *, archived=False):
    """Use the assignment and reviewed roles, not words on slides or the requested palette."""
    brief = data.get("brief", "")
    if not isinstance(brief,str):
        raise ValueError("brief must be text")
    if not archived and not data.get("scene"):
        # Distinguish the requested deliverable from a rejected style or a case being studied.
        brief = re.sub(r"(?:不要|别|不用|不需要|并非|不是|不做|避免|不想|不必|无需)\s*"
                       r"(?:做成|当成|改成|像|模仿|做|按|是)?(?:一份|一个)?(?:商业|创业|融资|产品|项目)?"
                       r"(?:路演|融资推介|产品发布会|商业计划书)|\b(?:not|no|avoid) (?:a )?(?:pitch deck|product launch)\b",
                       "", brief, flags=re.I)
        brief = re.sub(r"(?:产品|创业|融资)?路演(?:的)?(?:案例|复盘|分析|研究|示例)", "", brief)
    scene = data.get("scene") or next(k for k, (rx, _) in SCENES.items() if re.search(rx, brief, re.I))
    if not isinstance(scene,str) or scene not in SCENES:
        raise ValueError("unknown presentation scene")
    if archived or data.get("scene"):
        return scene
    if re.search(r"路演|融资(?:推介|演练)|产品发布会|\b(?:pitch deck|product launch)\b", brief, re.I):
        return "pitch"
    if re.search(r"开题|组会(?!议)|答辩|文献综述|论文精读|学术报告|研究汇报|\b(?:journal club|paper review|research (?:talk|presentation)|thesis|dissertation|seminar)\b", brief, re.I):
        return "course" if scene == "course" else "research"
    if scene != "general":
        return scene
    if re.search(r"教学|授课|习题课|课件|课程设计|课堂笔记|\b(?:lecture|coursework|lesson plan)\b", brief, re.I):
        return "course"
    roles = set()
    for s in data.get("slides") or []:
        if isinstance(s, dict) and not s.get("appendix"):
            for v in (s.get("visual_type"), s.get("preview_role"),
                      (s["story"].get("role") if isinstance(s.get("story"), dict) else None),
                      (s["layout"].get("id") if isinstance(s.get("layout"), dict) else None)):
                if isinstance(v, str):
                    roles.add(v.casefold())
    if (roles & {"method", "methodology", "theorem", "derivation", "研究方法", "推导", "定理"}
            and roles & {"experiment", "ablation", "proof", "limitations", "实验", "消融", "证明", "局限"}):
        return "research"
    return scene


def design_mode(data, scene):
    mode = data.get("design_mode", "auto")
    if mode not in ("auto", "academic", "expressive"):
        raise ValueError("design_mode must be auto, academic or expressive")
    if data.get("fixed_design") or data.get("reconstruction"):
        return "preserve"
    if mode == "auto":
        return "academic" if scene in ("course", "research") else "expressive"
    return mode


def resolve(data, defaults=None, *, archived=False):
    """Explicit project choices beat an opted-in profile, then scene defaults."""
    scene = scene_for(data, archived=archived)
    overrides = {**(defaults or {}), **{k: data[k] for k in ("density", "whitespace") if k in data},
                 **data.get("options", {})}
    teaching = scene in ("course", "research") or (not archived and design_mode(data, scene) == "academic")
    density = overrides.get("density", "rich" if teaching or scene == "analysis" else "standard")
    if density not in DENSITIES:
        raise ValueError("unknown presentation density")
    compact = teaching and density == "rich" and not (data.get("fixed_design") or data.get("reconstruction"))
    return scene, density, overrides.get("whitespace", "compact" if compact else "balanced")


def is_content(slide):
    roles = (slide.get("prompt_role"), slide.get("preview_role"), slide.get("visual_type"),
             slide["layout"].get("id") if isinstance(slide.get("layout"),dict) else None)
    return not any(r in ("cover", "section", "divider", "transition", "closing") for r in roles)


def lecture_detail(slide):
    """Exclude intentional pauses and discussion prompts from density diagnostics."""
    story = slide.get("story")
    return is_content(slide) and not any(r in ("quiz", "discussion", "qa", "pause", "提问", "讨论",
                                                 "cover", "section", "divider", "transition", "closing")
        for r in (slide.get("prompt_role"), slide.get("preview_role"), slide.get("visual_type"),
                  slide["layout"].get("id") if isinstance(slide.get("layout"),dict) else None,
                  story.get("role") if isinstance(story, dict) else None))


def dense_academic(data):
    scene, density, _ = resolve(data)
    return design_mode(data, scene) == "academic" and density in ("rich", "reading")
