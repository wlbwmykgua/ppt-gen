"""Embed reviewed static TrueType files in an otherwise immutable PresentationML deck.

PowerPoint font parts are EOT containers, not bare .ttf files. See
https://www.w3.org/submissions/EOT/#FileFormat and
https://learn.microsoft.com/en-us/typography/opentype/spec/os2#fstype
Only the kit's verified OFL assets and explicitly authorized extra font files are
eligible. No inference of a redistribution licence from a system font name.
"""
from __future__ import annotations

import hashlib
import posixpath
import struct
from collections import defaultdict
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree as ET

import font_match

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
RID = "{" + R + "}id"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
FONT_TYPE = "application/x-fontdata"
PARTS = "ppt/presentation.xml", "ppt/_rels/presentation.xml.rels", "[Content_Types].xml"
STYLES = "regular", "bold", "italic", "boldItalic"
EOT = struct.Struct("<4I10sBBIHH7I16x")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _xml(data):
    root = ET.fromstring(data, parser=ET.XMLParser(resolve_entities=False, no_network=True))
    if root.getroottree().docinfo.doctype:
        raise ValueError("DTDs are not valid in presentation parts")
    return root


def _sfnt(data):
    """Extract the metadata required by the EOT 0x20001 header, without rewriting sfnt."""
    if data[:4] != b"\x00\x01\x00\x00" or len(data) < 12:
        raise ValueError("not a static TrueType file")
    tables = {}
    count = struct.unpack_from(">H", data, 4)[0]
    if len(data) < 12 + count * 16:
        raise ValueError("truncated sfnt directory")
    for tag, _, offset, size in struct.iter_unpack(">4sIII", data[12:12 + count * 16]):
        if tag in tables or offset + size > len(data):
            raise ValueError("bad sfnt directory")
        tables[tag] = memoryview(data)[offset:offset + size]
    required = (b"head", b"OS/2", b"name", b"glyf", b"loca", b"cmap", b"maxp", b"hhea", b"hmtx")
    if not all(tables.get(tag) for tag in required) or b"fvar" in tables:
        raise ValueError("requires a non-variable TrueType font with outlines and OS/2")
    os2, names, head = (tables[t] for t in (b"OS/2", b"name", b"head"))
    if len(os2) < 78 or len(head) < 54 or len(names) < 6:
        raise ValueError("incomplete sfnt metadata")
    fs_type = struct.unpack_from(">H", os2, 8)[0]
    # Whole fonts only: allow Installable or Editable, with optional No Subsetting.
    if fs_type not in (0, 8, 0x100, 0x108):
        raise ValueError(f"fsType={fs_type:#06x} not approved for editable embedding")
    _, count, offset = struct.unpack_from(">HHH", names)
    if offset < 6 + count * 12 or offset > len(names):
        raise ValueError("invalid name table")
    english, aliases = {}, set()
    for platform, enc, lang, key, length, start in struct.iter_unpack(">6H", names[6:6 + count * 12]):
        if platform != 3 or enc not in (1, 10) or key not in (1, 2, 4, 5):
            continue
        end = offset + start + length
        if end > len(names):
            raise ValueError("truncated font names")
        name = bytes(names[offset + start:end]).decode("utf-16be")
        if key == 1:
            aliases.add(name.casefold())
        if lang == 0x409 and name:
            english[key] = name
    if not all(k in english for k in (1, 2, 5, 4)):
        raise ValueError("missing English Windows EOT names")
    selection = struct.unpack_from(">H", os2, 62)[0]
    slot = STYLES[int(bool(selection & 32)) + 2 * (selection & 1)]
    return dict(names=[english[k] for k in (1, 2, 5, 4)], aliases=aliases,
                style=slot, fs_type=fs_type, panose=bytes(os2[32:42]),
                weight=struct.unpack_from(">H", os2, 4)[0], italic=selection & 1,
                ranges=struct.unpack_from(">4I", os2, 42) +
                       (struct.unpack_from(">2I", os2, 78) if len(os2) >= 86 else (0, 0)),
                checksum=struct.unpack_from(">I", head, 8)[0])


def _eot(ttf, info):
    strings = bytearray()
    for name in info["names"] + [""]:  # RootString empty; no URL-bound payload.
        raw = name.encode("utf-16le")
        strings += struct.pack("<HH", 0, len(raw)) + raw
    header = EOT.pack(EOT.size + len(strings) + len(ttf), len(ttf), 0x20001, 0,
                      info["panose"], 1, info["italic"], info["weight"],
                      info["fs_type"], 0x504C, *info["ranges"], info["checksum"])
    return header + strings + ttf


def _check_eot(blob):
    if len(blob) < 82:
        raise ValueError("truncated EOT")
    total, length, version, flags = struct.unpack_from("<4I", blob)
    if (total != len(blob) or not 0 < length < total - 80 or
            version not in (0x10000, 0x20001, 0x20002) or blob[34:36] != b"LP"):
        raise ValueError("invalid EOT header or size")
    pos = 80
    fields = []
    for i in range(4 if version == 0x10000 else 5):
        if pos + 4 > total - length:
            raise ValueError("missing EOT string length")
        pad, size = struct.unpack_from("<HH", blob, pos)
        pos += 4
        if pad or size % 2 or pos + size > total - length:
            raise ValueError("malformed EOT string")
        fields.append(blob[pos:pos + size].decode("utf-16le"))
        pos += size
    if version != 0x20002 and pos + length != total:
        raise ValueError("unexpected bytes between EOT names and payload")
    if flags or version != 0x20001:
        return None  # Existing third-party part; not attested to by this implementation.
    ttf = blob[-length:]
    meta = _sfnt(ttf)
    if fields[:4] != meta["names"] or _eot(ttf, meta) != blob:
        raise ValueError("EOT metadata differs from its TrueType payload")
    return _sha(ttf)


def _relationships(rels):
    by_id = {r.get("Id"): r for r in rels.findall(REL)}
    if not all(by_id) or len(by_id) != len(rels.findall(REL)):
        raise ValueError("invalid or duplicate presentation relationship ID")
    return by_id


def _target(rel):
    target = rel.get("Target", "")
    if not target or rel.get("TargetMode", "Internal") != "Internal" or "\\" in target:
        raise ValueError("expected internal slide/font relationship")
    return posixpath.normpath(posixpath.join("ppt", target)).lstrip("/")


def _uses(z, pres, rels, warnings, locations=None):
    """Actual nonempty runs only. Do not treat a theme's entire catalogue as usage."""
    uses = defaultdict(set)
    characters = defaultdict(set)
    by_id = _relationships(rels)
    inherited = set()
    slides = pres.findall(f"{P}sldIdLst/{P}sldId")
    if not slides:
        raise ValueError("no active slides")
    for number, sid in enumerate(slides, 1):
        rel = by_id.get(sid.get(RID))
        if rel is None or rel.get("Type") != R + "/slide":
            raise ValueError(f"bad slide relationship on page {number}")
        slide = _xml(z.read(_target(rel)))
        for text in slide.iter(A + "t"):
            if not (text.text or "").strip():
                continue
            run = text.getparent()
            para = run.getparent()
            if para is None or para.tag != A + "p":
                inherited.add(number)
                continue
            ppr = para.find(A + "pPr")
            level = int(ppr.get("lvl", "0")) if ppr is not None else 0
            body = para.getparent()
            defaults = [run.find(A + "rPr"), para.find(f"{A}pPr/{A}defRPr"),
                        body.find(f"{A}lstStyle/{A}lvl{level+1}pPr/{A}defRPr"),
                        body.find(f"{A}lstStyle/{A}defPPr/{A}defRPr")]
            defaults = [r for r in defaults if r is not None]
            def flag(key):
                return next((r.get(key) for r in defaults if key in r.attrib), "0") in ("1", "true", "on")
            style = STYLES[int(flag("b")) + 2 * flag("i")]
            fonts = {}
            for script in ("latin", "ea", "cs", "sym"):
                for r in defaults:
                    face = r.find(A + script)
                    if face is not None:
                        fonts[script] = face.get("typeface", "").strip()
                        break
            # Distinct Latin and East Asian faces are common, even on the same run.
            # A number of generators write only a:latin for all scripts.
            selected = defaultdict(set)
            for ch in text.text.strip():
                cp = ord(ch)
                if (0x2E80 <= cp <= 0xD7FF or 0xF900 <= cp <= 0xFAFF or
                        0xFF00 <= cp <= 0xFFEF or 0x20000 <= cp <= 0x323AF):
                    selected["ea"].add(ch)
                elif 0x590 <= cp <= 0xDFF:
                    selected["cs"].add(ch)
                elif not ch.isspace():
                    selected["latin"].add(ch)
            for script, chars in selected.items():
                name = fonts.get(script) or fonts.get("latin")
                if not name or name.startswith("+"):
                    inherited.add(number)
                else:
                    uses[name].add(style)
                    characters[name.casefold()].update(chars)
                    if locations is not None:
                        locations[(name, style)][number].update(chars)
    if inherited:
        if locations is not None:
            for page in inherited:
                locations[("", "")][page] = set()
        warnings.append("Theme/inherited faces unresolved on slide(s): " +
                        ", ".join(map(str, sorted(inherited))))
    return uses, characters


def _candidates(uses, characters, extras, warnings):
    files = []
    if uses:
        for row in font_match.catalog():
            font_match.verify(row)
            files.append((font_match.ROOT / row["file"], row))
    files.extend((Path(path), None) for path in extras)
    candidates = {}
    for path, expected in files:
        try:
            if path.suffix.lower() != ".ttf" or not path.is_file():
                raise ValueError("expected a regular .ttf file")
            data = path.read_bytes()
            info = _sfnt(data)
        except (ValueError, OSError, struct.error) as exc:
            if expected:
                raise ValueError(f"bad bundled font {path.name}: {exc}") from exc
            warnings.append(f"Skipped {path.name}: {exc}")
            continue
        if expected and expected["family"] != info["names"][0]:
            raise ValueError(f"catalog family mismatch: {path.name}")
        for name in uses:
            if name.casefold() not in info["aliases"]:
                continue
            if expected:
                absent = font_match.missing(expected, characters[name.casefold()])
                if absent:
                    warnings.append(f"{name}: {len(absent)} requested characters missing from the font; check fallback")
            key = (name.casefold(), info["style"])
            value = (path, info, _sha(data))
            if key in candidates and candidates[key][2] != value[2]:
                raise ValueError(f"conflicting font files: {name}/{info['style']}")
            candidates[key] = value
    return candidates


def _inventory(z, pres, rels, types):
    """Bind font family -> style -> rId -> content type -> actual EOT bytes."""
    listing = pres.findall(P + "embeddedFontLst")
    if len(listing) > 1:
        raise ValueError("duplicate embedded font list")
    families, existing = {}, {}
    by_id = _relationships(rels)
    targets, consumed = set(), set()
    for record in pres.findall(f"{P}embeddedFontLst/{P}embeddedFont"):
        fonts = record.findall(P + "font")
        name = fonts[0].get("typeface", "").casefold() if len(fonts) == 1 else ""
        if not name or name in families:
            raise ValueError("missing or duplicate embedded font family")
        families[name] = record
        for entry in record:
            if entry.tag == P + "font":
                continue
            if entry.tag not in [P + s for s in STYLES]:
                raise ValueError("unsupported embedded font slot")
            slot = entry.tag[len(P):]
            rid = entry.get(RID)
            rel = by_id.get(rid)
            if (rel is None or rel.get("Type") != R + "/font" or
                    rid in consumed or (name, slot) in existing):
                raise ValueError("missing or duplicate font relationship")
            target = _target(rel)
            if target not in z.namelist() or target in targets:
                raise ValueError("missing or reused font part")
            overrides = [x.get("ContentType") for x in types.findall(CT + "Override")
                         if x.get("PartName") == "/" + target]
            defaults = [x.get("ContentType") for x in types.findall(CT + "Default")
                        if x.get("Extension", "").lower() == target.split(".")[-1].lower()]
            if (overrides or defaults) != [FONT_TYPE]:
                raise ValueError("incorrect font content type")
            digest = _check_eot(z.read(target))
            existing[(name, slot)] = (target, digest)
            targets.add(target)
            consumed.add(rid)
    if consumed != {k for k, r in by_id.items() if r.get("Type") == R + "/font"}:
        raise ValueError("orphaned font relationship")
    if any(n.endswith(".fntdata") and n not in targets for n in z.namelist()):
        raise ValueError("orphaned font part")
    return families, existing


def _page_label(pages):
    ranges = []
    for n in sorted(pages):
        if ranges and ranges[-1][1] + 1 == n:
            ranges[-1][1] = n
        else:
            ranges.append([n, n])
    return "第 " + "、".join(str(a) if a == b else f"{a}–{b}" for a, b in ranges) + " 页"


def delivery_notice(deck, *, classroom=False):
    """Inspect saved bytes, not the embedding plan. Never persist this in classroom.json."""
    locations = defaultdict(lambda: defaultdict(set))
    with ZipFile(deck) as z:
        pres, rels, types = _parts(z)
        _uses(z, pres, rels, [], locations)
        if not locations:
            return None
        _, embedded = _inventory(z, pres, rels, types)
        enabled = pres.get("embedTrueTypeFonts") in ("1", "true", "on")

    kit = {r["sha256"]: r for r in font_match.catalog()}
    findings, advisory = defaultdict(set), defaultdict(set)
    for (family, style), pages in locations.items():
        if not family:
            findings["主题或继承字体未确认"].update(pages)
            continue
        face = family.casefold()
        slot = (face, style)
        info = embedded.get(slot)
        suffix = {"regular": "", "bold": "粗体", "italic": "斜体", "boldItalic": "粗斜体"}[style]
        if not info:
            reason = "未嵌入" if not suffix else f"未嵌入{suffix}"
        elif not enabled or info[1] is None:
            reason = "嵌入状态未确认"
        elif info[1] not in kit:
            reason = "有嵌入记录，字形覆盖未核实"
        else:
            row = kit[info[1]]
            if face != row["family"].casefold() and face not in _sfnt(
                    (font_match.ROOT / row["file"]).read_bytes())["aliases"]:
                reason = "嵌入的字库与声明不符"
            elif style != "regular":
                reason = "字形与嵌入字重不符"
            else:
                for n, chars in pages.items():
                    if font_match.missing(row, "".join(chars)):
                        findings[f"{family} 字库缺字"].add(n)
                advisory[f"{family} 已嵌入，目标设备未实测"].update(pages)
                continue
        findings[f"{family} {reason}"].update(pages)

    # Keep the user-facing line short; the full page list stays available to QA.
    items = [{"detail": label, "pages": sorted(pages)}
             for label, pages in (findings or advisory).items()]
    summary = "；".join(f"{i['detail']}（{_page_label(i['pages'])}）" for i in items[:3])
    if len(items) > 3:
        summary += f" 等 {len(items)} 项"
    risk = "，换电脑可能替换字体或换行" if findings else ""
    action = ("静态汇报优先打开「02-课堂放映版.pptx」，PDF 备用。"
              if classroom else "换电脑前请试播这些页面，检查字形和换行。")
    return {"level": "warning" if findings else "advisory", "items": items,
            "message": f"字体兼容性提醒：{summary}{risk}。{action}"}


def _record(pres, name):
    listing = pres.find(P + "embeddedFontLst")
    if listing is None:
        listing = ET.Element(P + "embeddedFontLst")
        # Insert before the first later CT_Presentation child, never after extLst.
        after = {"custShowLst", "photoAlbum", "custDataLst", "kinsoku",
                 "defaultTextStyle", "modifyVerifier", "extLst"}
        idx = next((i for i, node in enumerate(pres)
                    if node.tag in {P + t for t in after}), len(pres))
        pres.insert(idx, listing)
    record = ET.SubElement(listing, P + "embeddedFont")
    ET.SubElement(record, P + "font", typeface=name)
    return record


def _unique(prefix, suffix, reserved):
    n = 1
    while f"{prefix}{n}{suffix}" in reserved:
        n += 1
    key = f"{prefix}{n}{suffix}"
    reserved.add(key)
    return key


def _parts(z):
    names = z.namelist()
    if len(names) != len(set(names)):
        raise ValueError("duplicate package member")
    if any(n.lower().startswith("_xmlsignatures/") for n in names):
        raise ValueError("cannot change a digitally signed presentation")
    roots = tuple(_xml(z.read(n)) for n in PARTS)
    if roots[0].tag != P + "presentation":
        raise ValueError("expected transitional PresentationML")
    return roots


def _plan(z, extra_fonts):
    pres, rels, types = _parts(z)
    warnings, embedded, changed = [], [], {}
    families, existing = _inventory(z, pres, rels, types)
    uses, characters = _uses(z, pres, rels, warnings)
    candidates = _candidates(uses, characters, extra_fonts, warnings)
    ids, parts = set(_relationships(rels)), set(z.namelist())
    for name, styles in sorted(uses.items()):
        family = name.casefold()
        slots = {slot for slot in styles if (family, slot) in candidates}
        missing = styles - slots
        if missing:
            warnings.append(f"{name}: no approved exact " + "/".join(sorted(missing)) +
                            " face; check substitution or simulated styling")
            if (family, "regular") in candidates:
                slots.add("regular")
        for slot in sorted(slots, key=STYLES.index):
            key = (family, slot)
            path, info, digest = candidates[key]
            old = key in existing
            if old:
                target, actual = existing[key]
                if digest != actual:
                    raise ValueError(f"stale or unverifiable existing font: {name}/{slot}")
                if pres.get("embedTrueTypeFonts") not in ("1", "true", "on"):
                    raise ValueError("existing font parts with embedding flag disabled")
            else:
                if family not in families:
                    families[family] = _record(pres, name)
                record = families[family]
                rid = _unique("rId", "", ids)
                target = _unique("ppt/fonts/font", ".fntdata", parts)
                entry = ET.Element(P + slot, {RID: rid})
                later = {P + s for s in STYLES[STYLES.index(slot) + 1:]}
                record.insert(next((i for i, n in enumerate(record) if n.tag in later), len(record)), entry)
                ET.SubElement(rels, REL, Id=rid, Type=R + "/font", Target=target[4:])
                data = path.read_bytes()
                if _sha(data) != digest:
                    raise ValueError(f"font changed during export: {path.name}")
                changed[target] = _eot(data, info)
            embedded.append(dict(family=name, style=slot, sha256=digest, part=target,
                                 fs_type=info["fs_type"], reused=old))
    if len(existing) > sum(e["reused"] for e in embedded):
        warnings.append("Other pre-existing font parts preserved; not verified against approved fonts")
    if changed:
        pres.set("embedTrueTypeFonts", "1")
        pres.set("saveSubsetFonts", "0")
        defaults = [x for x in types.findall(CT + "Default")
                    if x.get("Extension", "").lower() == "fntdata"]
        if not defaults:
            types.insert(0, ET.Element(CT + "Default", Extension="fntdata", ContentType=FONT_TYPE))
        elif len(defaults) != 1 or defaults[0].get("ContentType") != FONT_TYPE:
            raise ValueError("conflicting default .fntdata content type")
        for key, root in zip(PARTS, (pres, rels, types)):
            changed[key] = ET.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
    report = dict(embedded=embedded, warnings=warnings, explicit_families=sorted(uses),
                  scope="Explicit slide text and local defaults only; masters, notes, chart labels and themes not certified")
    return changed, report


def _check(source, output, changed, report):
    """Re-open and walk the actual package; compare *all* members to the frozen plan."""
    with ZipFile(output) as dest:
        roots = _parts(dest)
        if set(dest.namelist()) != (set(source.namelist()) | set(changed)):
            raise ValueError("package part list changed unexpectedly")
        _, fonts = _inventory(dest, *roots)
        for item in report["embedded"]:
            key = item["family"].casefold(), item["style"]
            if fonts.get(key) != (item["part"], item["sha256"]):
                raise ValueError("missing or incorrect embedded TrueType payload")
        for part in dest.namelist():
            expected = changed[part] if part in changed else source.read(part)
            if dest.read(part) != expected:
                raise ValueError(f"unexpected content in {part}")
    return report


def embed(source: Path, output: Path, extra_fonts=()):
    """Write and validate a new copy; explicitly supplied extra_fonts must be authorized."""
    with ZipFile(source) as z:
        changed, report = _plan(z, extra_fonts)
        with ZipFile(output, "x", compression=ZIP_DEFLATED) as dest:
            for part in z.namelist():
                if part not in changed:
                    dest.writestr(part, z.read(part))
            for part, data in changed.items():
                dest.writestr(part, data)
        return _check(z, output, changed, report)


def verify(source: Path, output: Path, extra_fonts=()):
    """Recompute authorized embedding from the source; never trust a previous report."""
    with ZipFile(source) as z:
        changed, report = _plan(z, extra_fonts)
        return _check(z, output, changed, report)
