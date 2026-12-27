"""Check an independently frozen outline against actual display copy, not a list of found claims."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from story_review import review
from slide_defaults import dense_academic


def string(value):
    return isinstance(value, str) and bool(value.strip())


def strings(values, *, empty=False):
    return (isinstance(values, list) and (empty or bool(values))
            and all(string(v) for v in values) and len(set(values)) == len(values))


def normalize(text):
    # Preserve superscripts, signs, case, units and decimal precision in scientific notation.
    return " ".join(unicodedata.normalize("NFC", text).split())


def contains(text, anchor):
    anchor = normalize(anchor)
    if not anchor:
        return False
    # A spaced unary sign is common in OCR. Keep decimals and thousands intact,
    # without treating adjacent Chinese words as part of the number.
    left = r"(?<![\d.−-])(?<!\d,)(?<![−-] )" if anchor[0].isdigit() else ""
    right = r"(?!\d|[.,]\d|[eE][+−-]?\d)" if anchor[-1].isdigit() else ""
    return bool(re.search(left + re.escape(anchor) + right, normalize(text)))


def copy_text(slide):
    # Deliberately exclude critical_fields, purpose, data, speaker_takeaway and other metadata.
    fields = ("title", "subtitle", "body_copy", "body", "copy", "required_text", "labels",
              "chart_text", "table_text", "footer", "source_footer")
    return "\n".join(t for key in fields for value in [slide.get(key)]
                     for t in (value if isinstance(value, list) else [value]) if string(t))


def read_bound(binding):
    if not isinstance(binding, dict) or not string(binding.get("path")):
        raise ValueError("missing content_baseline {path, sha256}")
    path = Path(binding["path"])
    if not path.is_absolute():
        raise ValueError("content_baseline.path must be absolute")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != binding.get("sha256"):
        raise ValueError("content_baseline changed; review the upstream outline again")
    return json.loads(raw)


def inventory(baseline, manifest=None):
    if (not isinstance(baseline, dict) or type(baseline.get("schema_version")) is not int
            or baseline["schema_version"] != 1
            or baseline.get("status") != "locked" or not isinstance(baseline.get("points"), list)
            or not baseline["points"]):
        raise ValueError("expected locked content baseline v1 with nonempty points")
    hashes = baseline.get("source_hashes")
    if not isinstance(hashes, dict) or not hashes:
        raise ValueError("content baseline requires source_hashes")
    sources = {s["id"]: s.get("sha256") for s in (manifest or {}).get("sources", [])
               if isinstance(s, dict) and string(s.get("id"))}
    for key, digest in hashes.items():
        if (not string(key) or not string(digest) or not re.fullmatch("[0-9a-f]{64}", digest)
                or (manifest is not None and sources.get(key) != digest)):
            raise ValueError(f"content baseline: unknown or changed source {key}")
    points = {}
    for n, point in enumerate(baseline["points"], 1):
        if not isinstance(point, dict) or not all(string(point.get(k)) for k in
                                                  ("id", "source_id", "locator", "meaning")):
            raise ValueError(f"point {n}: need id, source_id, locator and meaning")
        key = point["id"]
        if key in points or point["source_id"] not in hashes:
            raise ValueError(f"{key}: duplicate point or unbound source")
        if point.get("level") not in ("required", "support", "optional"):
            raise ValueError(f"{key}: select required, support or optional")
        if point.get("channel") not in ("screen", "notes", "defense"):
            raise ValueError(f"{key}: select screen, notes or defense")
        if not strings(point.get("anchors")) or not strings(point.get("avoid", []), empty=True):
            raise ValueError(f"{key}: supply distinct literal anchors and optional stale phrases")
        points[key] = point
    return points


def audit(baseline, ledger, *, manifest=None, notes=None, visible=None, embedded=None,
          allow_pending=True):
    """Only screen text can discharge a screen requirement. Never invent missing targets."""
    points = inventory(baseline, manifest)
    slides = ledger.get("slides") if isinstance(ledger, dict) else None
    if not isinstance(slides, list) or not slides or not all(isinstance(s, dict) for s in slides):
        raise ValueError("need an ordered, nonempty slides array")
    ids = [s.get("id") for s in slides]
    if not strings(ids):
        raise ValueError("each slide needs a distinct stable id")
    for name, items in (("notes", notes), ("visible", visible), ("embedded", embedded)):
        if items is not None and (not isinstance(items, list) or len(items) != len(slides)):
            raise ValueError(f"{name}: page count mismatch")
    report = review(slides, ledger.get("scene", "general"), ledger.get("brief", ""),
                    detailed=dense_academic(ledger))
    errors = report["errors"]
    links, pending, omitted = {}, [], ledger.get("omitted_points", {})
    if not isinstance(omitted, dict) or not set(omitted) <= set(points):
        raise ValueError("omitted_points must map known optional IDs to reasons")
    for i, slide in enumerate(slides):
        sid = ids[i]
        keys = slide.get("point_ids")
        if not strings(keys, empty=True):
            raise ValueError(f"{sid}: supply point_ids without duplicates")
        if not keys and not string(slide.get("point_exemption")):
            errors.append(f"{sid}: explain a non-content page in point_exemption")
        note = notes[i] if notes is not None else {}
        if not isinstance(note, dict) or note.get("id", sid) != sid or note.get("page", i+1) != i+1:
            raise ValueError(f"{sid}: notes id or page mismatch")
        speech = "\n".join(t for k in ("script", "spoken_script", "speaker_notes", "transition")
                           if string(t := note.get(k)))
        defense = note.get("defense", "")
        if not isinstance(defense, str):
            raise ValueError(f"{sid}: defense must be text")
        screen = copy_text(slide) if visible is None else visible[i]
        native = embedded[i] if embedded is not None else ""
        for key in keys:
            if key not in points:
                errors.append(f"{sid}: unknown point {key}")
                continue
            point = points[key]
            links.setdefault(key, []).append(sid)
            channel = point["channel"]
            for phrase in point.get("avoid", []):
                if any(contains(text, phrase) for text in (screen, speech, defense, native)):
                    errors.append(f"{sid}:{key} 正文或讲稿仍有已弃用表述：{phrase}")
            if channel == "screen":
                evidence = screen
            elif notes is not None:
                evidence = speech if channel == "notes" else defense
            elif embedded is not None:
                evidence = native
            elif allow_pending:
                pending.append(f"{sid}:{key}")
                continue
            else:
                errors.append(f"{sid}:{key}: {channel} is not in this delivery")
                continue
            missing = [v for v in point["anchors"] if not contains(evidence, v)]
            if missing:
                errors.append(f"{sid}:{key} {point['meaning']} — {channel} 缺少 {missing}")
    for key, point in points.items():
        if key in omitted:
            if key in links or not string(omitted[key]) or point["level"] != "optional":
                errors.append(f"{key}: only an unassigned optional point may be omitted with reason")
        elif key not in links:
            errors.append(f"{key} 未安排：{point['meaning']} ({point['locator']})")
    if not links:
        errors.append("no outline points mapped to slides")
    report.update(links=links, pending=pending, omitted=omitted)
    return report


def check_ledger(data, **kwargs):
    return audit(read_bound(data.get("content_baseline")), data, **kwargs)


def note_alerts(titles, texts, previous=None, *, duplicates=True):
    """Triage possible stale notes. Legitimate repeats and changed examples need judgment."""
    warnings, seen = [], {}
    for i, (title, text) in enumerate(zip(titles, texts)):
        value = normalize(text)
        if not value:
            continue
        if duplicates and value in seen and titles[seen[value]] != title:
            warnings.append(f"第{seen[value]+1}、{i+1}页标题不同，备注完全相同；检查是否误复制。")
        seen.setdefault(value, i)
        if previous and i < len(previous) and previous[i]:
            before, after, old_note = previous[i]
            if normalize(old_note) == value and normalize(before) != normalize(after):
                removed = [v for v in dict.fromkeys(re.findall(r"\d+(?:[.,]\d+)*%?", before))
                           if not contains(after, v) and contains(value, v)]
                if removed:
                    warnings.append(f"第{i+1}页正文已改，备注仍提及旧数值 {removed}；请核对口径。")
    return warnings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--notes", type=Path)
    args = parser.parse_args()
    try:
        document = json.loads(args.ledger.read_text(encoding="utf-8"))
        result = check_ledger(document,
            manifest=json.loads(args.source_manifest.read_text(encoding="utf-8")),
            notes=json.loads(args.notes.read_text(encoding="utf-8"))["slides"] if args.notes else None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(int(bool(result["errors"])))
