"""Opt-in Office Math for reviewed, standalone equation pictures in WPS presentations."""
import hashlib
import io
import json
import re
import shutil
import subprocess
from copy import deepcopy
from zipfile import ZipFile

from lxml import etree as ET
from pptx.oxml.ns import qn
from pptx.oxml import parse_xml
from edit_probe import unique_keys
from offline_prepare import check_binding

ZONE = "{http://schemas.microsoft.com/office/drawing/2010/main}m"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
COMMANDS = set("frac sqrt sum prod min max leq geq le ge neq in times div cdot pm approx "
               "alpha beta gamma delta theta lambda mu sigma pi rho log ln exp left right "
               "infty mathbb mathrm".split())


def convert(tex):
    """Parse one plain expression locally. A failed conversion never substitutes guessed text."""
    if (not isinstance(tex,str) or not 1 <= len(tex.strip()) <= 500 or
            not re.fullmatch(r"[A-Za-z0-9 .,:+\-*/=()<>_^{}\[\]|\\]+",tex) or
            any(cmd not in COMMANDS for cmd in re.findall(r"\\([A-Za-z]+|.|$)",tex))):
        raise ValueError("unsupported or empty TeX expression; keep the picture")
    tool=shutil.which("pandoc")
    if not tool:
        raise ValueError("native math requires local Pandoc; keep the picture")
    try:
        result=subprocess.run([tool,"--sandbox","--fail-if-warnings","--from=markdown+tex_math_dollars","--to=pptx"],
                              input=("$$"+tex.strip()+"$$\n").encode(), capture_output=True, timeout=10, check=True)
    except (subprocess.SubprocessError,OSError) as exc:
        raise ValueError("could not parse verified math; keep the picture") from exc
    with ZipFile(io.BytesIO(result.stdout)) as package:
        slide=ET.fromstring(package.read("ppt/slides/slide1.xml"))
        zones=list(slide.iter(ZONE))
        if ("ppt/slides/slide2.xml" in package.namelist() or len(zones)!=1 or
                len(list(zones[0].iter(M+"oMath")))!=1 or not any(t.text for t in zones[0].iter(M+"t"))):
            raise ValueError("expected a single native equation")
    zone=zones[0]
    for cmd,tag in (("frac","f"),("sqrt","rad"),("sum","nary")):
        if tex.count("\\"+cmd) > len(list(zone.iter(M+tag))):
            raise ValueError("missing math structure")
    return zone


def signature(obj):
    """Check equation contents and geometry without relying on XML namespace prefixes."""
    zones=list(obj._element.iter(ZONE))
    if len(zones)!=1 or obj._element.tag!=qn("p:sp"):
        raise ValueError("expected an editable equation")
    return (obj.left,obj.top,obj.width,obj.height,
            [(n.tag,sorted(n.attrib.items()),n.text) for n in zones[0].iter()])

def replace(slide,spec,page):
    src=json.loads(check_binding(spec["authority"]).read_bytes(),object_pairs_hook=unique_keys)
    ident=spec["id"]
    if (type(ident) is not int or type(src.get("page")) is not int or type(src.get("id")) is not int or
            src["page"]!=page or src["id"]!=ident or src.get("verification") not in ("verified","user-authority") or
            not isinstance(src.get("source_locator"),str) or not src["source_locator"].strip()):
        raise ValueError("equation needs a verified source for this page and picture")
    candidates=[s for s in slide.shapes if s.shape_id==ident]
    if len(candidates)!=1 or candidates[0]._element.tag!=qn("p:pic"):
        raise ValueError("expected one standalone equation picture")
    pic=candidates[0]
    p=pic._element
    tr=p.find(".//"+qn("a:xfrm"))
    if (tr is None or pic.rotation or any(tr.get(k) not in (None,"0","false") for k in ("flipH","flipV"))
            or any((pic.crop_bottom,pic.crop_top,pic.crop_left,pic.crop_right)) or pic.is_placeholder
            or any(n.get(qn("r:id")) or n.get(qn("r:link")) for n in p.iter())
            or src.get("image_sha256")!=hashlib.sha256(pic.image.blob).hexdigest()):
        raise ValueError("modified, linked or mismatched equation picture")
    pt=spec["font_pt"]
    family=spec["font_family"]
    color=spec.get("color","000000")
    if (type(pt) not in (int,float) or not 6<=pt<=96 or not isinstance(family,str) or not family.strip()
            or not re.fullmatch("[0-9A-Fa-f]{6}",color)):
        raise ValueError("invalid equation typography")
    zone=convert(src["tex"])
    def node(parent,name,**attrs):
        return ET.SubElement(parent,qn(name),**attrs)
    def style(parent,name):
        fmt=node(parent,name,sz=str(round(pt*100)),lang="en-US")
        node(node(fmt,"a:solidFill"),"a:srgbClr",val=color)
        node(fmt,"a:latin",typeface=family)
        return fmt

    # Keep the original shape ID, z-order and exact picture rectangle. WPS may
    # select only the bitmap if the zone is wrapped in a picture fallback.
    shape=ET.Element(qn("p:sp"))
    nv=node(shape,"p:nvSpPr")
    nv.append(deepcopy(p.find(".//"+qn("p:cNvPr"))))
    node(nv,"p:cNvSpPr",txBox="1")
    node(nv,"p:nvPr")
    props=node(shape,"p:spPr")
    props.append(deepcopy(tr))
    node(node(props,"a:prstGeom",prst="rect"),"a:avLst")
    node(props,"a:noFill")
    body=node(shape,"p:txBody")
    node(node(body,"a:bodyPr",lIns="0",rIns="0",tIns="0",bIns="0",anchor="ctr",wrap="none"),"a:noAutofit")
    node(body,"a:lstStyle")
    para=node(body,"a:p")
    align=node(para,"a:pPr",algn="ctr")
    node(align,"a:buNone")
    style(align,"a:defRPr")
    for run in zone.iter(M+"r"):
        if run.find(M+"t") is not None:
            run.find(M+"t").addprevious(style(run,"a:rPr"))
    para.append(zone)
    style(para,"a:endParaRPr")
    rid=p.find(".//"+qn("a:blip")).get(qn("r:embed"))
    p.getparent().replace(p,parse_xml(ET.tostring(shape)))
    # drop_rel counts r:id, but pictures and picture bullets use r:embed.
    if not any(rid in n.attrib.values() for n in slide._element.iter()):
        slide.part.drop_rel(rid)
    return signature(next(s for s in slide.shapes if s.shape_id==ident))
