"""Render final editable PPTX once locally; package and verify a font-free slideshow."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

import local_runtime as rt

WIDTH, HEIGHT = 1920, 1080


def _check_svg(data: bytes):
    """Allow fragment references (e.g. local gradients), not linked resources."""
    if re.search(rb"<!(?:DOCTYPE|ENTITY)|<\?xml-stylesheet", data, re.I):
        raise ValueError("external SVG declarations are not supported")
    tree = ET.fromstring(data)
    for node in tree.iter():
        if node.tag.rsplit("}", 1)[-1].lower() in ("script", "foreignobject"):
            raise ValueError("active SVG content is not supported")
        for key, value in node.attrib.items():
            if key.rsplit("}", 1)[-1].lower() in ("href", "src", "base") and not value.startswith("#"):
                raise ValueError("external SVG references are not supported")
        for value in [node.text or "", *node.attrib.values()]:
            if re.search(r"""@import|url\s*\((?!\s*['"]?#)""", value, re.I):
                raise ValueError("external SVG references are not supported")


def _inspect(path: Path):
    # Reuse package CRC, XML, relationship, orphan and media checks, without
    # making an export import the final QA CLI while it is being initialised.
    from validate_delivery import inspect_opc_package, ordered_slide_parts, P_SLD_SIZE
    result = {"errors": [], "warnings": []}
    main = "ppt/presentation.xml"
    pkg = inspect_opc_package(path, result, path.name, main)
    parts = ordered_slide_parts(pkg, result, path.name) if pkg else []
    if result["errors"] or not parts:
        raise ValueError("; ".join(result["errors"]) or "no ordered slides")
    size = pkg.roots[main].find(P_SLD_SIZE)
    cx, cy = (int(size.get(k, 0)) if size is not None else 0 for k in ("cx", "cy"))
    if cx <= 0 or cx * 9 != cy * 16:
        raise ValueError(f"expected an exact 16:9 slide canvas, got {cx} by {cy}")
    for i, part in enumerate(parts, 1):
        if pkg.roots[part].get("show", "1").lower() not in ("1", "true", "on"):
            raise ValueError(f"hidden slide {i}: prepare a reviewed presentation copy first")
    for rels in pkg.rels.values():
        for rel in rels.values():
            if rel.resolved is None and not rel.rel_type.endswith("/hyperlink"):
                raise ValueError("static export requires self-contained media and data")
    with zipfile.ZipFile(path) as archive:
        for name in pkg.names:
            if name.lower().endswith(".svg"):
                _check_svg(archive.read(name))
    return pkg, parts, cx, cy


def _run(tool, *args):
    executable = rt.locate_tool(tool) if tool in ("libreoffice", "pdftoppm") else tool
    if not executable:
        raise RuntimeError(f"missing executable: {tool}")
    result = subprocess.run(
        [executable, *args], capture_output=True, text=True, timeout=180,
        env={**os.environ, "LC_ALL": "C"} if tool != "libreoffice" else None,
    )
    if result.returncode or "Syntax Error" in result.stderr:
        raise RuntimeError(f"{tool} failed: {(result.stderr or result.stdout)[-800:]}")
    return result.stdout


def _render_pdf(pdf: Path, directory: Path, expected: int):
    ppm = rt.locate_tool("pdftoppm")
    if not ppm:
        raise RuntimeError("missing executable: pdftoppm")
    info = Path(ppm).with_name("pdfinfo" + Path(ppm).suffix)
    if not info.is_file():
        info = shutil.which("pdfinfo")
    if not info:
        raise RuntimeError("Poppler pdfinfo is needed to verify PDF geometry")
    details = _run(str(info), "-f", "1", "-l", str(expected), str(pdf.absolute()))
    count = re.search(r"(?m)^Pages:\s+(\d+)", details)
    if not count or int(count[1]) != expected:
        raise ValueError("PDF page count mismatch")
    sizes = re.findall(r"(?m)^Page\s+\d+ size:\s+([\d.]+) x ([\d.]+) pts", details)
    rotations = re.findall(r"(?m)^Page\s+\d+ rot:\s+(-?\d+)", details)
    # LibreOffice rounds page sizes to fractions of a point in its PDF writer.
    if (len(sizes) != expected or rotations != ["0"] * expected or
            any(abs(float(w) / float(h) - 16 / 9) > 0.001 for w, h in sizes)):
        raise ValueError("unexpected PDF page geometry or rotation")
    _run("pdftoppm", "-png", "-scale-to-x", str(WIDTH), "-scale-to-y", str(HEIGHT),
         "-W", str(WIDTH), "-H", str(HEIGHT), str(pdf.absolute()), str(directory / "page"))
    paths = sorted(directory.glob("page-*.png"), key=lambda p: int(p.stem.split("-")[1]))
    if [int(p.stem.split("-")[1]) for p in paths] != list(range(1, expected + 1)):
        raise ValueError("PDF did not render all pages in order")
    return paths


def _pdf_from_source(source: Path, directory: Path):
    options = {
        "SelectPdfVersion": {"type": "long", "value": "2"},
        "UseLosslessCompression": {"type": "boolean", "value": "true"},
        "ReduceImageResolution": {"type": "boolean", "value": "false"},
        "ExportHiddenSlides": {"type": "boolean", "value": "false"},
        "ExportNotes": {"type": "boolean", "value": "false"},
        "ExportNotesPages": {"type": "boolean", "value": "false"},
        "ExportOnlyNotesPages": {"type": "boolean", "value": "false"},
    }
    _run("libreoffice", "--headless", "-env:UserInstallation=" + (directory / "profile").as_uri(),
         "--convert-to", "pdf:impress_pdf_Export:" + json.dumps(options),
         "--outdir", str(directory), str(source.absolute()))
    pdf = directory / (source.stem + ".pdf")
    if not pdf.is_file() or not pdf.stat().st_size:
        raise RuntimeError("LibreOffice did not produce a PDF")
    return pdf


def _check_show(show: Path, pages: list[Path]) -> list[dict]:
    from validate_delivery import decode_image_bytes, decode_image_path

    pkg, parts, cx, cy = _inspect(show)
    if len(parts) != len(pages):
        raise ValueError("static PPTX page count mismatch")
    if any(n.startswith(("ppt/notesSlides/", "ppt/fonts/", "ppt/embeddings/")) for n in pkg.names):
        raise ValueError("unexpected notes, fonts or embedded objects in static PPTX")
    deck = Presentation(str(show))
    records = []
    for i, (slide, path) in enumerate(zip(deck.slides, pages, strict=True), 1):
        if len(slide.shapes) != 1 or slide.shapes[0].shape_type != MSO_SHAPE_TYPE.PICTURE:
            raise ValueError(f"expected exactly one picture on slide {i}")
        pic = slide.shapes[0]
        if ((pic.left, pic.top, pic.width, pic.height) != (0, 0, cx, cy) or
                pic.rotation or any([pic.crop_top, pic.crop_right, pic.crop_bottom, pic.crop_left]) or
                pic._element.xpath(".//a:xfrm[@flipH or @flipV] | .//p:cNvPr[@hidden] | "
                                   ".//a:blip/* | .//a:prstGeom[@prst!='rect'] | .//a:custGeom")):
            raise ValueError(f"slide {i} is not an unaltered full-canvas picture")
        blob = pic.image.blob
        width, height, pixels, _ = decode_image_bytes(blob)
        if (width, height) != (WIDTH, HEIGHT) or pic.image.ext != "png":
            raise ValueError(f"invalid PNG type or size on slide {i}")
        if decode_image_path(path)[:3] != (width, height, pixels):
            raise ValueError(f"slide {i} does not match the corresponding PDF page")
        records.append({"page": i, "width_px": width, "height_px": height,
                        "sha256": hashlib.sha256(blob).hexdigest()})
    return records


def verify(show: Path, pdf: Path, expected_pages: int) -> dict:
    """Re-render the PDF locally and verify the embedded image pixels in presentation order."""
    if type(expected_pages) is not int or expected_pages < 1:
        raise ValueError("expected a positive page count")
    with tempfile.TemporaryDirectory(prefix="ppt-gen-verify-show-") as tmp:
        pages = _render_pdf(Path(pdf), Path(tmp), expected_pages)
        return {"pages": _check_show(Path(show), pages), "warnings": []}


def _warnings(pkg):
    issues = []
    names = {node.tag.rsplit("}", 1)[-1] for name, root in pkg.roots.items()
             if name.startswith(("ppt/slides/", "ppt/slideMasters/", "ppt/slideLayouts/"))
             for node in root.iter()}
    if names & {"timing", "transition", "anim"}:
        issues.append("动画和切换仅保留静态画面，请核对逐步显示的内容是否重叠。")
    if (names & {"audio", "video", "media", "audioFile", "videoFile", "oleObj"} or
            any(n.lower().endswith((".gif", ".mp4", ".mov", ".mp3", ".wav", ".avi"))
                for n in pkg.names)):
        issues.append("放映版与 PDF 不保留音视频、动图或嵌入对象的交互行为。")
    if names & {"hlinkClick", "hlinkHover"}:
        issues.append("整页图片放映版的链接不可点击。")
    return issues


def warnings(source: Path) -> list[str]:
    """Return the same static limitations that export() reports."""
    return _warnings(_inspect(Path(source))[0])


def export(source: Path, show: Path, pdf: Path) -> dict:
    """Build both static outputs from one isolated, checked copy. Never replace a file."""
    source, show, pdf = Path(source), Path(show), Path(pdf)
    if show.suffix.lower() != ".pptx" or pdf.suffix.lower() != ".pdf":
        raise ValueError("expected .pptx and .pdf output paths")
    for target in (show, pdf):
        if target.is_symlink() or target.exists():
            raise FileExistsError(target)
    with tempfile.TemporaryDirectory(prefix="ppt-gen-show-") as tmp:
        root = Path(tmp).resolve()
        copy = root / "final.pptx"
        shutil.copyfile(source, copy)
        pkg, parts, cx, cy = _inspect(copy)
        issues = _warnings(pkg)
        rendered = _pdf_from_source(copy, root)
        pages = _render_pdf(rendered, root, len(parts))
        output = root / "static.pptx"
        deck = Presentation()
        deck.slide_width, deck.slide_height = cx, cy
        for path in pages:
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            slide.shapes.add_picture(str(path), 0, 0, cx, cy)
        deck.save(str(output))
        records = _check_show(output, pages)
        if rt.sha256(copy) != rt.sha256(source):
            raise ValueError("source changed while exporting")
        created = []
        try:
            for src, dst in ((output, show), (rendered, pdf)):
                with src.open("rb") as reader, dst.open("xb") as writer:
                    created.append(dst)
                    shutil.copyfileobj(reader, writer)
        except BaseException:
            for path in created:
                path.unlink(missing_ok=True)
            raise
        return {"pages": records, "warnings": issues}
