#!/usr/bin/env python3
"""Create a new classroom handoff from the explicitly selected, saved final PPTX."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from PIL import Image, ImageChops, ImageStat
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from lxml import etree as ET
import font_match

from local_runtime import sha256
import portable_fonts
import static_show

FILES = {"editable": "01-可编辑版.pptx", "show": "02-课堂放映版.pptx", "pdf": "03-备用.pdf"}
MANIFEST = "classroom.json"


def require_authority(state, source):
    """An explicit saved hand-edited input outranks earlier generation stages."""
    authority = state.get("inputs", {}).get("classroom-source")
    if not authority:
        outputs = state.get("deliverable_artifacts", {})
        authority = next((outputs[k] for k in ("ppt-notes", "revised-pptx", "editable-pptx")
                          if k in outputs and k in state.get("deliverables", [])), None)
    if (not authority or authority.get("status") != "current"
            or Path(authority["path"]).resolve() != source or sha256(source) != authority["sha256"]):
        raise ValueError("Not the registered final PPTX; confirm and register the latest classroom-source")


def inputs(source, extra_fonts):
    if not source.is_file() or source.suffix.lower() != ".pptx":
        raise ValueError("Specify the saved final .pptx, not a directory or PDF")
    with zipfile.ZipFile(source) as z:
        names = z.namelist()
        if len(set(names)) != len(names) or z.testzip():
            raise ValueError("Damaged or ambiguous PPTX package")
        if any(name.lower().startswith("_xmlsignatures/") for name in names):
            raise ValueError("A signed original must not be repackaged")
    prs = Presentation(source)
    if not prs.slides or not prs.slide_height or prs.slide_width * 9 != prs.slide_height * 16:
        raise ValueError("Expected a nonempty exact 16:9 source")
    if all(all(shape.shape_type == MSO_SHAPE_TYPE.PICTURE for shape in slide.shapes)
           for slide in prs.slides):
        raise ValueError("Image-only slides: supply the final editable PPTX, not a playback copy")
    return {"source_sha256": sha256(source), "page_count": len(prs.slides),
            "authorized_font_hashes": [sha256(path) for path in extra_fonts]}


def check_pages(source, editable, show, count, aliases=None):
    # Match the renderer, DPI and lossless settings used to create the playback slides.
    with tempfile.TemporaryDirectory(prefix="ppt-gen-reopen-") as tmp:
        def reopen(path, role):
            folder = Path(tmp) / role
            folder.mkdir()
            if role != "show":
                path = render_copy(path, folder, aliases)
            return static_show._render_pdf(static_show._pdf_from_source(path, folder), folder, count)

        original = reopen(source, "source")
        # Independent, exact 1920x1080 comparison, including the actual presentation order.
        # Matching the supplied PDF alone cannot rule out a stale show+PDF pair.
        static_show._check_show(show, original)
        sets = original, reopen(editable, "editable"), reopen(show, "show")
        for page, paths in enumerate(zip(*sets, strict=True), 1):
            with Image.open(paths[0]) as im:
                base = im.convert("RGB")
            lo, hi = base.convert("L").getextrema()
            if hi - lo < 4:
                raise ValueError(f"Page {page}: blank or uniform source; check the original")
            # Only the secondary playback-layout check is coarse: Office resamples the
            # full-page bitmap on reopen, which shifts thin rules by a fraction of a pixel.
            for path, name, limit, size in ((paths[1], "editable", .1, (960, 540)),
                                            (paths[2], "show", 3., (480, 270))):
                with Image.open(path) as im:
                    actual = im.convert("RGB").resize(size, Image.Resampling.LANCZOS)
                diff = ImageChops.difference(base.resize(size, Image.Resampling.LANCZOS), actual)
                delta = max(ImageStat.Stat(diff).mean)
                if delta > limit:
                    raise ValueError(f"Page {page}: {name} render differs from final source ({delta:.3f} > {limit})")


def local_aliases(expected, families=()):
    """On macOS Impress resolves some CJK faces only under their CoreText display name."""
    swift = shutil.which("swift") if sys.platform == "darwin" else None
    if not swift or not (expected or families):
        return {}
    # A system face may be available for rendering even when redistribution
    # isn't approved. Verify its family: CoreText silently substitutes missing names.
    requested = {name: expected.get(name, "") for name in [*families, *expected]}
    lookup = """import CoreText
import Foundation
var result = [String:String]()
let data = FileHandle.standardInput.readDataToEndOfFile()
let inputs = try JSONDecoder().decode([String:String].self, from: data)
for (src, ps) in inputs {
    let n = ps.isEmpty ? src : ps
    let f = CTFontCreateWithName(n as CFString, 24, nil)
    let canonical = ps.isEmpty ? CTFontCopyFamilyName(f) : CTFontCopyPostScriptName(f)
    if canonical as String == n, let name = CTFontCopyLocalizedName(f, kCTFontFamilyNameKey, nil),
       name as String != src {
        result[src] = name as String
    }
}
print(String(data: try JSONSerialization.data(withJSONObject: result), encoding: .utf8)!)
"""
    try:
        return json.loads(subprocess.run([swift, "-e", lookup], input=json.dumps(requested),
                          capture_output=True, text=True, check=True, timeout=45).stdout)
    except (OSError, subprocess.SubprocessError):
        if expected:  # Keep the strict check for embedded faces.
            raise
        print("CoreText aliases unavailable; inspect system font substitution.", file=sys.stderr)
        return {}


def postscript(fonts):
    faces = {row["sha256"]: Path(row["file"]).stem for row in font_match.catalog()}
    return {r["family"]: faces[r["sha256"]] for r in fonts["embedded"]
            if r["sha256"] in faces}


def render_copy(deck, scratch, aliases):
    if not aliases:
        return deck
    dest = scratch / deck.name
    with zipfile.ZipFile(deck) as source, zipfile.ZipFile(dest, "x", zipfile.ZIP_DEFLATED) as out:
        for part in source.namelist():
            data = source.read(part)
            if part.startswith("ppt/") and part.endswith(".xml") and b"typeface=" in data:
                root = ET.fromstring(data, ET.XMLParser(resolve_entities=False, no_network=True))
                changed = False
                for face in root.iterfind(".//*[@typeface]"):
                    name = face.get("typeface")
                    if name in aliases:
                        face.set("typeface", aliases[name])
                        changed = True
                if changed:
                    data = ET.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
            out.writestr(part, data)
    return dest


def pdf_fonts(pdf, expected):
    exe = shutil.which("pdffonts")
    if not exe:
        return ["pdffonts unavailable; PDF embedding unverified"]
    result = subprocess.run([exe, str(pdf)], capture_output=True, text=True, check=True, timeout=60)
    lines = result.stdout.splitlines()
    if len(lines) < 2 or "emb" not in lines[0]:
        raise ValueError("Unexpected pdffonts output")
    for row in lines[2:]:
        fields = row.rsplit(None, 5)
        if row.strip() and (len(fields) != 6 or fields[1] != "yes"):
            raise ValueError("Unembedded PDF font or invalid font report: " + row)
    used = {r.split()[0].split("+")[-1] for r in lines[2:] if r.strip()}
    missing = set(expected.values()) - used
    if missing:
        raise ValueError("Expected embedded font not seen in PDF; check for substitution: "
                         + ", ".join(sorted(missing)))
    return []


def inspect(source, folder, extra_fonts=()):
    info = inputs(source, extra_fonts)
    paths = {key: folder / name for key, name in FILES.items()}
    before = {key: sha256(path) for key, path in paths.items()}
    fonts = portable_fonts.verify(source, paths["editable"], extra_fonts)
    static = static_show.verify(paths["show"], paths["pdf"], info["page_count"])
    if len(static["pages"]) != info["page_count"]:
        raise ValueError("Mismatched page count")
    expected = postscript(fonts)
    issues = pdf_fonts(paths["pdf"], expected)
    notes = static_show.warnings(source)
    aliases = local_aliases(expected, fonts["explicit_families"])
    check_pages(source, paths["editable"], paths["show"], info["page_count"], aliases)
    if sha256(source) != info["source_sha256"] or any(
            sha256(path) != before[key] for key, path in paths.items()):
        raise ValueError("Files changed during verification")
    return {
        "schema_version": 1, "tool": "ppt-gen.classroom", **info,
        "outputs": {k: {"file": name, "sha256": before[k]} for k, name in FILES.items()},
        "fonts": fonts, "pages": static["pages"],
        "warnings": list(dict.fromkeys([*fonts["warnings"], *notes,
                                       *static.get("warnings", []), *issues])),
        "classroom_device_tested": False,
    }


def verify(source, folder, extra_fonts=()):
    if (not folder.is_dir() or any(p.is_symlink() for p in folder.iterdir())
            or {p.name for p in folder.iterdir() if p.name != ".DS_Store"} !=
            {*FILES.values(), MANIFEST}):
        raise ValueError("Classroom bundle must contain exactly the declared files")
    stored = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    if not isinstance(stored, dict) or stored.get("source_sha256") != sha256(source):
        raise ValueError("Source changed: build a new classroom bundle from the latest saved file")
    for role, name in FILES.items():
        if stored["outputs"][role] != {"file": name, "sha256": sha256(folder / name)}:
            raise ValueError(f"Changed classroom file: {name}")
    actual = inspect(source, folder, extra_fonts)
    if actual != stored:
        raise ValueError("Classroom manifest differs from recomputed verification")
    return actual


def build(source, folder, extra_fonts=()):
    """Stage, independently inspect, then publish only into an unused directory."""
    if folder.exists() or folder.is_symlink():
        raise FileExistsError("Use a new versioned output directory")
    original = inputs(source, extra_fonts)
    static_show.warnings(source)  # reject hidden slides and unsafe links before rendering
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".classroom-") as tmp:
        root = Path(tmp)
        editable = root / FILES["editable"]
        fonts = portable_fonts.embed(source, editable, extra_fonts)
        with tempfile.TemporaryDirectory() as tmp_render:
            aliases = local_aliases(postscript(fonts), fonts["explicit_families"])
            render = render_copy(editable, Path(tmp_render), aliases)
            static_show.export(render, root / FILES["show"], root / FILES["pdf"])
        record = inspect(source, root, extra_fonts)
        if any(record[k] != v for k, v in original.items()):
            raise ValueError("Source or font changed during export")
        (root / MANIFEST).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                                     encoding="utf-8")
        folder.mkdir(exist_ok=False)
        for name in [*FILES.values(), MANIFEST]:
            (root / name).rename(folder / name)
    return record


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["build", "verify", "embed"])
    cli.add_argument("source", type=Path, help="Exact final saved editable PPTX")
    cli.add_argument("output", type=Path, help="Bundle directory; for embed only, a NEW .pptx")
    cli.add_argument("--font", action="append", type=Path, default=[],
                     help="Explicitly authorized static .ttf; repeat at verification")
    args = cli.parse_args()
    source, dest = (path.expanduser().resolve() for path in (args.source, args.output))
    extra = [p.expanduser().resolve() for p in args.font]
    if args.output.expanduser().is_symlink():
        cli.error("output may not be a link")
    if args.mode == "embed":
        if dest.exists() or dest.suffix.lower() != ".pptx":
            cli.error("specify a new .pptx path")
        identity = inputs(source, extra)
        portable_fonts.embed(source, dest, extra)
        report = portable_fonts.verify(source, dest, extra)
        if identity != inputs(source, extra):
            raise ValueError("Input changed during embedding")
    else:
        report = (build if args.mode == "build" else verify)(source, dest, extra)
    deck = dest if args.mode == "embed" else dest / FILES["editable"]
    notice = portable_fonts.delivery_notice(deck, classroom=args.mode != "embed")
    if notice:
        report = dict(report, font_reminder=notice)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, zipfile.BadZipFile,
            subprocess.SubprocessError) as exc:
        raise SystemExit(f"Classroom export failed: {exc}") from exc
