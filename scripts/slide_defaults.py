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


def resolve(data, defaults=None):
    """Explicit project choices beat an opted-in profile, then scene defaults."""
    scene = data.get("scene") or next(
        k for k, (rx, _) in SCENES.items() if re.search(rx, data.get("brief", ""), re.I))
    if scene not in SCENES:
        raise ValueError("unknown presentation scene")
    overrides = {**(defaults or {}), **{k: data[k] for k in ("density", "whitespace") if k in data},
                 **data.get("options", {})}
    teaching = scene in ("course", "research")
    density = overrides.get("density", "rich" if teaching or scene == "analysis" else "standard")
    if density not in DENSITIES:
        raise ValueError("unknown presentation density")
    compact = teaching and density == "rich" and not (data.get("fixed_design") or data.get("reconstruction"))
    return scene, density, overrides.get("whitespace", "compact" if compact else "balanced")


def is_content(slide):
    roles = (slide.get("prompt_role"), slide.get("preview_role"), slide.get("visual_type"),
             (slide.get("layout") or {}).get("id"))
    return not any(r in ("cover", "section", "divider", "transition", "closing") for r in roles)
