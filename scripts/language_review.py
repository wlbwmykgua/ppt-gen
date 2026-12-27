"""Read a saved deck for editorial review. Signals locate passages; they never authorize edits."""
import argparse
import json
from pathlib import Path
import re

from slide_roles import P, lines, shapes


def page_record(package, part, page, objects, title_id, related):
    # The revision inventory also has id:, name: and title aliases for the same object.
    screen = {k: v for k, v in objects.items() if k.startswith(("shape-", "table:")) and v.strip()}
    notes = []
    links = [r for r in package.rels.get(part, {}).values() if r.rel_type.rstrip("/").endswith("/notesSlide")]
    for link in links:
        root = package.roots.get(link.resolved)
        if root is None:
            continue
        for shape, _, _ in shapes(root):
            ph = shape.find(".//" + P + "ph")
            if ph is None or ph.get("type", "obj") in {"body", "obj"}:
                notes.extend(lines(shape))
    return {"page": page, "title_id": title_id, "screen": screen, "related": related,
            "notes": "\n".join(notes), "notes_ambiguous": len(links) > 1 or any(
                link.resolved not in package.roots for link in links)}


def signals(pages):
    """Keep raw copy out of routine QA. Include all pages in the separate local reading view."""
    hints, previous, run = [], set(), 0
    for row in pages:
        n, screen, notes = row["page"], row["screen"], row["notes"]
        title = screen.get(row["title_id"], "")
        if row["notes_ambiguous"]:
            hints.append([n, "核对备注关系"])
        if not screen:
            hints.append([n, "无可定位文字，查看原页"])
        if sum(len(re.findall(r"[？?]+", t)) for t in screen.values()) >= 3:
            hints.append([n, "同页多处设问"])
        run = run + 1 if title.endswith(("？", "?")) else 0
        if run == 3:
            hints.append([n, "连续三页设问标题"])
        current = set()
        spoken = "".join(notes.split())
        for key, value in screen.items():
            line = "".join(value.split()).rstrip("。.")
            if len(line) < 12 or key.startswith("table:"):
                continue
            if line in current or line in previous:
                hints.append([n, "本页或上页整段重复", key])
            current.add(line)
            if line in spoken and key != row["title_id"]:
                hints.append([n, "备注原样复述画面", key])
        previous = current
    return {"pages": len(pages), "notes_pages": [r["page"] for r in pages if r["notes"]],
            "review_hints": hints}


def read_deck(path, reader):
    before = reader.sha256_file(path)
    result = {"errors": [], "warnings": [], "metrics": {}}
    main = "ppt/presentation.xml"
    package = reader.inspect_opc_package(path, result, "language", main)
    parts = reader.ordered_slide_parts(package, result, "language") if package else []
    if result["errors"] or not parts:
        raise ValueError("; ".join(result["errors"]) or "Missing presentation or slides")
    size = package.roots[main].find(P + "sldSz")
    height = int(size.get("cy", 6858000)) if size is not None else 6858000
    pages = [page_record(package, part, n, *reader.slide_text_objects(package.roots[part], height),
                         reader.slide_related_text(package, part)) for n, part in enumerate(parts, 1)]
    if before != reader.sha256_file(path):
        raise ValueError("Deck changed while reading; reopen the latest version")
    return {"sha256": before, "warnings": result["warnings"], "summary": signals(pages), "slides": pages}


if __name__ == "__main__":
    import validate_delivery

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(read_deck(args.deck, validate_delivery), ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
