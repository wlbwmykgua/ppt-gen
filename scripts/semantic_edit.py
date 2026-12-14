"""Apply reviewed object relationships to an immutable, already reconstructed deck."""
from __future__ import annotations

import argparse
import io
import json
import math
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_CONNECTOR
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt, Emu
from edit_probe import unique_keys, walk
from offline_prepare import binding, check_binding
from slide_roles import title_for


def element(tag, **attrs):
    node = OxmlElement(tag)
    for key, value in attrs.items():
        node.set(key, str(value))
    return node


def by_id(slide):
    return {obj.shape_id: obj for obj in slide.shapes}


def discard(obj):
    obj._element.getparent().remove(obj._element)


def merge_lines(slide, spec):
    """Join reviewed OCR rows in a single frame without losing individual runs."""
    pool = by_id(slide)
    objs = [pool[i] for i in spec["ids"]]
    if len(objs)<2 or any(not x.has_text_frame or len(x.text_frame.paragraphs)!=1 for x in objs):
        raise ValueError("merge requires two or more single-line text objects")
    first = objs[0]
    frame = first.text_frame
    first.name = spec["name"]
    first.height = max(x.top+x.height for x in objs)-first.top
    first.width = max(x.left+x.width for x in objs)-first.left
    for a,b in zip(objs,objs[1:]):
        if b.top <= a.top:
            raise ValueError("merge lines must be ordered vertically")
        frame._txBody.append(deepcopy(b.text_frame.paragraphs[0]._p))
        discard(b)
    step = round((objs[-1].top-objs[0].top)/(len(objs)-1))
    for para in frame.paragraphs:
        para.line_spacing = Emu(step)
    frame.word_wrap = True


def bullet(p, color, glyph, distance, picture=None, size=285000):
    # Both picture and character bullets belong to the table paragraph, not to slide space.
    pp = p._p.get_or_add_pPr()
    for n in list(pp):
        if n.tag.rsplit("}",1)[-1].startswith("bu"):
            pp.remove(n)
    pp.set("marL",str(distance))
    pp.set("indent",str(-distance))
    nodes=[]
    if picture:
        nodes.append(element("a:buSzPct",val=size))
        item=element("a:buBlip")
        blip=element("a:blip")
        blip.set(qn("r:embed"), picture)
        item.append(blip)
    else:
        clr=element("a:buClr")
        clr.append(element("a:srgbClr",val=color))
        nodes.extend([clr,element("a:buFont",typeface="Arial")])
        item=element("a:buChar",char=glyph)
    for node in nodes+[item]:
        pp.insert_element_before(node,"a:tabLst","a:defRPr","a:extLst")


def anchor_cells(slide, spec):
    pool=by_id(slide)
    host=pool[spec["table"]]
    table=host.table
    for fmt in spec.get("format",[]):
        for i,row in enumerate(table.rows,1):
            if i not in fmt.get("rows",[i]):
                continue
            for j,cell in enumerate(row.cells,1):
                if j not in fmt.get("columns",[j]):
                    continue
                for k in ("margin_left","margin_top","margin_right","margin_bottom"):
                    if k in fmt:
                        setattr(cell,k,Pt(fmt[k]))
                for para in cell.text_frame.paragraphs:
                    if "line_pt" in fmt:
                        para.line_spacing=Pt(fmt["line_pt"])
                    for r in para.runs:
                        if "font_pt" in fmt:
                            r.font.size=Pt(fmt["font_pt"])
                        if "bold" in fmt:
                            r.font.bold=fmt["bold"]
    for item in spec["cells"]:
        cell=table.cell(item["row"]-1,item["column"]-1)
        if min(item["row"],item["column"])<1 or not cell.text:
            raise ValueError("invalid table decoration target")
        key=item.get("picture")
        rid=None
        if key:
            photo=pool[key]
            rid=photo._element.find(".//"+qn("a:blip")).get(qn("r:embed"))
            if not rid:
                raise ValueError("cell picture must be embedded")
            discard(photo)
        distance=Pt(item.get("indent_pt",12))
        cell.margin_left=Pt(item.get("margin_pt",6))
        for i,p in enumerate(cell.text_frame.paragraphs):
            if i in item.get("skip",[]):
                p._p.get_or_add_pPr().set("marL",str(distance))
            else:
                bullet(p,item.get("color","456ABE"),item.get("glyph","•"),distance,rid,item.get("size",285000))
    for sid in spec.get("old_marks",[]):
        obj=pool[sid]
        if obj.has_table or (obj.has_text_frame and obj.text.strip()):
            raise ValueError("cannot discard table or text as a decoration")
        discard(obj)


def replace_objects(slide, obj, spec):
    pool=by_id(slide)
    replace=[pool[i] for i in spec.get("replace_ids",[])]
    if replace:
        if obj.shape_id in spec["replace_ids"]:
            raise ValueError("replacement cannot refer to its own id")
        replace[0]._element.addprevious(obj._element)
        for old in replace:
            discard(old)


def table_from_data(slide, spec):
    data=json.loads(check_binding(spec["authority"]).read_text(encoding="utf-8"))
    rows=data["rows"]
    if data.get("verification") not in ("verified","user-authority") or not data.get("source_locator"):
        raise ValueError("table requires documented values")
    if not rows or not rows[0] or any(not isinstance(row,list) or len(row)!=len(rows[0])
            or not all(isinstance(s,str) for s in row) for row in rows):
        raise ValueError("table needs a rectangular array of approved strings")
    obj=slide.shapes.add_table(len(rows),len(rows[0]),*spec["box_emu"])
    obj.name=spec["name"]
    for row,values in zip(obj.table.rows,rows):
        for cell,value in zip(row.cells,values):
            cell.text=value
    for attr,items in (("width",obj.table.columns),("height",obj.table.rows)):
        if attr+"s_emu" in spec:
            sizes=spec[attr+"s_emu"]
            if len(sizes)!=len(items) or min(sizes)<=0 or sum(sizes)!=spec["box_emu"][2 if attr=="width" else 3]:
                raise ValueError("invalid table proportions")
            for item,val in zip(items,sizes):
                setattr(item,attr,val)
    replace_objects(slide,obj,spec)
    if spec.get("style"):
        anchor_cells(slide,{"cells":[],**spec["style"],"table":obj.shape_id})
    return obj


def connect(slide,spec):
    pool=by_id(slide)
    kind=MSO_CONNECTOR.CURVE if spec.get("curve") else MSO_CONNECTOR.STRAIGHT
    obj=slide.shapes.add_connector(kind,0,0,1,1)
    obj.name=spec["name"]
    obj.begin_connect(pool[spec["start"]],spec["start_site"])
    obj.end_connect(pool[spec["end"]],spec["end_site"])
    obj.line.color.rgb=RGBColor.from_string(spec.get("color","526490"))
    obj.line.width=Pt(spec.get("width_pt",1))
    replace_objects(slide,obj,spec)


def chart_from_data(slide, spec):
    path=check_binding(spec["authority"])
    src=json.loads(path.read_text(encoding="utf-8"))
    if src.get("verification") not in ("verified","user-authority") or not src.get("source_locator"):
        raise ValueError("chart requires documented, non-inferred data")
    labels=src["categories"]
    if not labels or not all(isinstance(x,str) and x.strip() and not x.startswith("=") for x in labels):
        raise ValueError("invalid chart categories")
    data=CategoryChartData()
    data.categories=labels
    if not src["series"]:
        raise ValueError("empty chart")
    for series in src["series"]:
        values=series["values"]
        if not series["name"].strip() or series["name"].startswith("=") or len(labels)!=len(values) or any(type(x) not in (int,float) or not math.isfinite(x) for x in values):
            raise ValueError("invalid or incomplete chart series")
        data.add_series(series["name"],values)
    kind={"line":XL_CHART_TYPE.LINE_MARKERS,"column":XL_CHART_TYPE.COLUMN_CLUSTERED,
          "bar":XL_CHART_TYPE.BAR_CLUSTERED,"pie":XL_CHART_TYPE.PIE}[spec["type"]]
    if spec["type"]=="pie" and len(src["series"])!=1:
        raise ValueError("pie requires exactly one series")
    x,y,w,h=spec["box_emu"]
    if min(w,h)<=0 or min(x,y)<0:
        raise ValueError("invalid chart rectangle")
    obj=slide.shapes.add_chart(kind,x,y,w,h,data)
    obj.name=spec["name"]
    obj.chart.has_legend=len(src["series"])>1
    obj.chart.has_title=False
    replace_objects(slide,obj,spec)
    return obj


def group(slide,spec):
    pool=by_id(slide)
    ids=spec["ids"]
    if len(set(ids))!=len(ids) or len(ids)<2 or any(i not in pool for i in ids):
        raise ValueError("group needs distinct, existing top-level member IDs")
    objs=[x for x in slide.shapes if x.shape_id in ids]
    if any(x.has_table or x.has_chart for x in objs):
        raise ValueError("native tables and charts must remain top-level")
    # Insert near the former back member instead of sending all groups to the front.
    parent=objs[0]._element.getparent()
    index=parent.index(objs[0]._element)
    obj=slide.shapes.add_group_shape(objs)
    obj.name=spec["name"]
    parent.insert(index,obj._element)
    return obj


def set_typeface(para, family, latin):
    """Override only the two reviewed typefaces, including fields and existing defaults."""
    for run in para._p.iterchildren(qn("a:r"), qn("a:fld")):
        if len(run.findall(qn("a:rPr"))) > 1:
            raise ValueError("ambiguous run properties")
        run.get_or_add_rPr()
    for props in para._p.iter(qn("a:rPr"), qn("a:defRPr"), qn("a:endParaRPr")):
        if any(len(props.findall(qn(tag))) > 1 for tag in ("a:latin", "a:ea")):
            raise ValueError("ambiguous run typefaces")
        props.get_or_add_latin().set("typeface", latin)
        ea = props.find(qn("a:ea"))
        if ea is None:
            ea = element("a:ea")
            props.insert_element_before(ea, "a:cs", "a:sym", "a:hlinkClick",
                                        "a:hlinkMouseOver", "a:rtl", "a:extLst")
        ea.set("typeface", family)


def adjust_text(obj, spec):
    if obj.has_table:
        frames = [cell.text_frame for cell in obj.table.iter_cells()]
    elif obj.has_text_frame:
        frames = [obj.text_frame]
    else:
        raise ValueError("font adjustments require a native text shape or table")
    if not any(frame.text.strip() for frame in frames):
        raise ValueError("font adjustments require nonempty native text")
    family = spec.get("font_family")
    latin = spec.get("latin_font_family", family)
    if "font_family" in spec or "latin_font_family" in spec:
        for name in (family, latin):
            if (not isinstance(name, str) or not name or name.strip() != name
                    or not name.isprintable() or name.startswith(("+mj-", "+mn-"))
                    or any(c in name for c in "/\\,;:")
                    or name.lower().endswith((".png", ".jpg", ".jpeg", ".svg", ".webp", ".ttf", ".otf", ".ttc"))):
                raise ValueError("font_family and optional latin_font_family must be explicit family names")
    scale = spec.get("font_scale", 1)
    if type(scale) not in (int, float) or not math.isfinite(scale) or scale <= 0:
        raise ValueError("font_scale must be a positive finite number")
    for frame in frames:
        for para in frame.paragraphs:
            if family:
                set_typeface(para, family, latin)
            if "font_scale" in spec:
                for run in para.runs:
                    if run.font.size is None:
                        raise ValueError("font_scale needs an explicit original font size")
                    run.font.size = Emu(round(run.font.size*scale))


def adjust(obj, spec):
    """Local corrections are relative to the exact hash-bound base only."""
    if "dx_pt" in spec:
        obj.left += Pt(spec["dx_pt"])
    if "dy_pt" in spec:
        obj.top += Pt(spec["dy_pt"])
    if {"font_family", "latin_font_family", "font_scale"}.intersection(spec):
        adjust_text(obj, spec)
    if "picture_outline" in spec:
        # Native, reversible PowerPoint picture frame (no change to image bytes).
        if obj._element.tag != qn("p:pic"):
            raise ValueError("picture_outline requires a picture")
        sp=obj._element.spPr
        old=sp.find(qn("a:prstGeom"))
        geom=element("a:custGeom")
        for tag in ("avLst","gdLst","ahLst","cxnLst"):
            geom.append(element("a:"+tag))
        geom.append(element("a:rect",l="l",t="t",r="r",b="b"))
        paths=element("a:pathLst")
        path=element("a:path",w=10000,h=10000)
        for index,(x,y) in enumerate(spec["picture_outline"]):
            cmd=element("a:lnTo" if index else "a:moveTo")
            cmd.append(element("a:pt",x=int(x*10000),y=int(y*10000)))
            path.append(cmd)
        path.append(element("a:close"))
        paths.append(path)
        geom.append(paths)
        sp.replace(old,geom)


def apply_adjustments(slide, items):
    if not isinstance(items, list):
        raise ValueError("adjustments must be a list")
    pool = {}
    for obj in walk(slide):
        if obj.shape_id in pool:
            raise ValueError("duplicate shape id")
        pool[obj.shape_id] = obj
    assigned = set()
    allowed = {"id", "dx_pt", "dy_pt", "font_family", "latin_font_family", "font_scale", "picture_outline"}
    for item in items:
        if not isinstance(item, dict) or set(item) - allowed or len(item) < 2:
            raise ValueError("invalid adjustment or unknown field")
        sid = item.get("id")
        if type(sid) is not int or sid < 1 or sid not in pool:
            raise ValueError(f"expected an existing positive shape id: {sid}")
        if "font_family" in item:
            if sid in assigned:
                raise ValueError(f"repeated font assignment for shape {sid}")
            assigned.add(sid)
    for item in items:
        adjust(pool[item["id"]], item)


def inventory(slide, height=6858000):
    root=slide._element
    ids=[x.get("id") for x in root.iter(qn("p:cNvPr"))]
    if len(ids)!=len(set(ids)):
        raise ValueError("duplicate shape id")
    groups={}
    for g in root.iter(qn("p:grpSp")):
        nv=g.find("./p:nvGrpSpPr/p:cNvPr",g.nsmap)
        groupname=nv.get("name")
        if groupname in groups:
            raise ValueError("ambiguous group name")
        groups[groupname]=[int(n.get("id")) for n in g.iter(qn("p:cNvPr")) if n is not nv]
    connections=[]
    for c in root.iter(qn("p:cxnSp")):
        pair=[]
        for tag in ("a:stCxn","a:endCxn"):
            end=c.find(".//"+qn(tag))
            if end is not None:
                if end.get("id") not in ids:
                    raise ValueError("orphan connector")
                pair.append(int(end.get("id")))
        if len(pair)==2:
            connections.append(pair)
    return {"title":title_for(root,height=height)[0], "groups":groups, "connections":connections,
            "tables":len(list(root.iter(qn("a:tbl")))), "cells":len(list(root.iter(qn("a:tc")))),
            "cell_pictures":len(list(root.iter(qn("a:buBlip")))),
            "native_charts":sum(1 for o in slide.shapes if o.has_chart),
            "pictures":len(list(root.iter(qn("p:pic")))),
            "text_shapes":sum(1 for sp in root.iter(qn("p:sp")) if any(t.text for t in sp.iter(qn("a:t"))))}


def run(plan_path, out, report):
    plan=json.loads(plan_path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    if plan.get("schema_version")!=1:
        raise ValueError("invalid semantic plan")
    src=check_binding(plan["input"])
    if out.exists() or report.exists() or out.resolve()==report.resolve():
        raise ValueError("choose new output and evidence paths")
    prs=Presentation(src)
    if len(prs.slides)!=len(plan["pages"]):
        raise ValueError("plan must cover all pages in order")
    for i,(slide,page) in enumerate(zip(prs.slides,plan["pages"]),1):
        if page["page"]!=i or page["title"]!=title_for(slide._element,height=prs.slide_height)[0]:
            raise ValueError(f"page {i} identity mismatch")
        pool=by_id(slide)
        if "adjustments" in page:
            apply_adjustments(slide, page["adjustments"])
        for item in page.get("names",[]):
            pool[item["id"]].name=item["name"]
        for block in page.get("paragraphs",[]):
            merge_lines(slide,block)
        for spec in page.get("cells",[]):
            anchor_cells(slide,spec)
        for spec in page.get("tables",[]):
            table_from_data(slide,spec)
        for spec in page.get("connectors",[]):
            connect(slide,spec)
        for spec in page.get("charts",[]):
            chart_from_data(slide,spec)
        for spec in page.get("groups",[]):
            group(slide,spec)
    buf=io.BytesIO()
    prs.save(buf)
    with ZipFile(buf) as z:
        if z.testzip() is not None:
            raise ValueError("corrupt output package")
    buf.seek(0)
    check=Presentation(buf)
    pages=[]
    for page,slide in zip(plan["pages"],check.slides):
        stats=inventory(slide,check.slide_height)
        if stats["title"]!=page["title"]:
            raise ValueError("changed title")
        for spec in page.get("groups",[]):
            if not set(spec["ids"]).issubset(stats["groups"][spec["name"]]):
                raise ValueError("incomplete group")
        for a,b in page.get("linked_groups",[]):
            if not any((x in stats["groups"][a] and y in stats["groups"][b]) or
                       (y in stats["groups"][a] and x in stats["groups"][b]) for x,y in stats["connections"]):
                raise ValueError(f"no connector between {a} and {b}")
        for spec in page.get("tables",[]):
            source=json.loads(check_binding(spec["authority"]).read_text(encoding="utf-8"))
            table=next(x.table for x in slide.shapes if x.has_table and x.name==spec["name"])
            if [[c.text for c in row.cells] for row in table.rows] != source["rows"]:
                raise ValueError("table data changed on reopen")
        for spec in page.get("charts",[]):
            source=json.loads(check_binding(spec["authority"]).read_text(encoding="utf-8"))
            graph=next(x.chart for x in slide.shapes if x.has_chart and x.name==spec["name"])
            if [list(s.values) for s in graph.series]!=[s["values"] for s in source["series"]] or not graph.part.chart_workbook.xlsx_part:
                raise ValueError("chart data or workbook missing on reopen")
        pages.append(stats)
    out.parent.mkdir(parents=True,exist_ok=True)
    report.parent.mkdir(parents=True,exist_ok=True)
    with out.open("xb") as fh:
        fh.write(buf.getvalue())
    record={"tool":"ppt-gen.semantic-edit","schema_version":1,"input":binding(src),
            "plan":binding(plan_path),"output":binding(out),"pages":pages,"needs_render_review":True}
    with report.open("x",encoding="utf-8") as fh:
        json.dump(record,fh,ensure_ascii=False,indent=2)
    return record


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","out","report"):
        cli.add_argument("--"+name,type=Path,required=True)
    args=cli.parse_args()
    print(json.dumps(run(args.plan,args.out,args.report),ensure_ascii=False,indent=2))
