"""Non-mutating story cues. Metadata can flag a review, not prove comprehension."""
import re
from itertools import groupby

from slide_defaults import SCENES


CHECKS = {
    "course": SCENES["course"][0],
    "research": SCENES["research"][0] + r"|研究贡献|对照实验|文献综述|\bresearch\b",
    "formula": r"公式|建模|方程|规划模型|目标函数|约束条件|定理|推导|\b(formula|theorem|equation|modeling|modelling)\b",
    "algorithm": r"算法|伪代码|剪枝|\b(algorithm|pseudocode)\b",
    "analysis": SCENES["analysis"][0] + r"|样本量|置信区间|实验结果|\b(data analysis|regression|statistics)\b",
    "defense": r"答辩|\bdefen[cs]e\b",
    "pitch": SCENES["pitch"][0] + r"|商业模式|盈利模式|\bpitch\b",
    "portrait": SCENES["portrait"][0] + r"|代表作品|\bbiography\b",
    "work": SCENES["work"][0] + r"|工作总结|\bstatus report\b",
}


def review(slides, scene="general", brief=""):
    """Use final sequence, never legacy page numbers. Undeclared prerequisites may be prior knowledge."""
    errors, warnings = [], []
    cues, rhythm = [str(brief)], []
    introduced, required, cases = {}, {}, {}
    if not isinstance(slides, list):
        errors.append("slides 应为页面数组")
        slides = []
    for n, slide in enumerate(slides, 1):
        if not isinstance(slide, dict):
            errors.append(f"第{n}页应为对象")
            continue
        label = f"第{n}页" + (f"({slide['id']})" if slide.get("id") else "")
        story = slide.get("story", {})
        if not isinstance(story, dict):
            errors.append(f"{label} story 应为对象")
            story = {}
        meta = {}
        for key in ("role", "transition", "case_id", "conditions"):
            if key in story:
                value = story[key]
                if isinstance(value, str) and value.strip():
                    meta[key] = value.strip()
                else:
                    errors.append(f"{label} story.{key} 应为非空字符串")
        for key, index in (("requires", required), ("introduces", introduced)):
            terms = story.get(key, [])
            if not isinstance(terms, list) or any(not isinstance(t, str) or not t.strip() for t in terms):
                errors.append(f"{label} story.{key} 应为非空字符串组成的数组")
                continue
            for term in terms:
                index.setdefault(term.strip(), (n, label))

        title = str(slide.get("title") or "").strip()
        role = (meta.get("role") or str(slide.get("visual_type") or "")).casefold()
        screen = title + " " + " ".join(str(slide.get(k, "")) for k in ("body_copy", "table_text", "chart_text"))
        cues.extend((role, screen, str(slide.get("purpose", "")), str(slide.get("question", ""))))
        case, condition = meta.get("case_id"), meta.get("conditions")
        if case and condition:
            # Do not mistake a budget of 11 for a displayed budget of 1.
            shown = re.search(r"(?<![0-9.,\-−])" + re.escape(condition) + r"(?![0-9]|[.,][0-9])", screen)
            cases.setdefault(case, {}).setdefault(condition, (label, bool(shown)))
        if role in ("cover", "closing", "section", "transition", "divider", "quiz", "discussion", "qa"):
            rhythm.append((label, "", False))
        else:
            rhythm.append((label, role, title.endswith(("?", "？"))))

    for term, (n, label) in required.items():
        if term in introduced and n < introduced[term][0]:
            warnings.append(f"{label}已用到「{term}」，{introduced[term][1]}才引入；核对先修知识，必要时先给直观解释。")
    for case, variants in cases.items():
        if len(variants) > 1 and not all(shown for _, shown in variants.values()):
            pages = "、".join(label for label, _ in variants.values())
            warnings.append(f"{pages}的案例「{case}」条件变化；核实是否有意，明确标注不同前提再比较结果。")

    # A local run prompts review, not a deck-wide ratio or a mandatory rewrite.
    for column in (1, 2):
        for key, run in groupby(rhythm, key=lambda r: r[column]):
            if not key or (column == 1 and key not in ("definition", "formula", "algorithm", "table", "定义", "公式", "算法", "表格")):
                continue
            labels = [row[0] for row in run]
            if len(labels) >= 4:
                cue = (f"连续讲解「{key}」，检查是否可穿插演算、反例或小结。" if column == 1
                       else "连续使用问句标题；引入和互动可保留，定义、方法、结果可直接点题。")
                warnings.append(f"{labels[0]}至{labels[-1]}{cue}")
    text = "\n".join(cues)
    checks = [k for k, rx in CHECKS.items() if k == scene or re.search(rx, text, re.I)]
    return {"checks": checks or ["general"], "errors": errors, "warnings": warnings}
