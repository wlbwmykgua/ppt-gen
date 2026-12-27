"""Apply reviewed object relationships to an immutable, already reconstructed deck."""
from __future__ import annotations

import argparse
import io
import json
import math
import re
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE, XL_TICK_MARK
from pptx.enum.shapes import MSO_CONNECTOR
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt, Emu
from edit_probe import unique_keys, walk
from offline_prepare import binding, check_binding
from slide_roles import title_for, rounded_wide
import native_math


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


def inline_math(slide, spec, page):
    """Restore one verified, plain arithmetic span. Never flatten complex TeX."""
    pool = by_id(slide)
    left, image, right = [pool[i] for i in spec["ids"]]
    if (image._element.tag != qn("p:pic") or not left.left < image.left < right.left
            or not max(o.top for o in (left,image,right)) < min(o.top+o.height for o in (left,image,right))
            or any(not o.has_text_frame or not o.text.strip() or len(o.text_frame.paragraphs)!=1
                   for o in (left,right))):
        raise ValueError("inline math requires adjacent text/picture/text on one line")
    if any(o._element.xpath(".//a:hlinkClick | .//a:hlinkMouseOver | .//a:fld | .//a:br")
           for o in (left,image,right)):
        raise ValueError("preserve links, fields and manual breaks as separate objects")
    if image.image.blob != check_binding(spec["image"]).read_bytes():
        raise ValueError("inline formula image mismatch")
    authority = json.loads(check_binding(spec["authority"]).read_text(encoding="utf-8"))
    line = spec["text"]
    copy = authority["slides"][page-1]
    if (copy.get("page",page)!=page or line not in copy.get("body_copy",[])
            or not line.startswith(left.text) or not line.endswith(right.text)):
        raise ValueError("inline formula is not the approved line")
    middle = line[len(left.text):-len(right.text)]
    tex = check_binding(spec["tex"]).read_text(encoding="utf-8")
    spans = re.findall(r"\$([^$]+)\$", tex)
    def plain(s):
        return "".join(s.split()).replace("−","-").replace(r"\div","÷").replace(r"\times","×")
    num = r"[+-]?[0-9]+(?:\.[0-9]+)?"
    if (len(spans)!=1 or "\\" in middle or not middle.isprintable()
            or any(re.search(r"[\d.]\s+[\d.]", v) for v in (middle,spans[0]))
            or plain(spans[0])!=plain(middle)
            or not re.fullmatch(num+r"[÷×*/+-]"+num+"="+num,plain(middle))):
        raise ValueError("not a matching simple arithmetic expression")
    para = left.text_frame.paragraphs[0]
    style = para.runs[-1]._r.find(qn("a:rPr"))
    run = para.add_run()
    if style is not None:
        run._r.insert(0,deepcopy(style))
    run.text = middle
    for other in right.text_frame.paragraphs[0].runs:
        para._p.insert_element_before(deepcopy(other._r),"a:endParaRPr")
    left.width = right.left+right.width-left.left
    if left.text!=line:
        raise ValueError("inline formula would lose text")
    adjust_text(left,spec)
    run.font.size = Pt(spec["font_pt"])
    discard(image)
    discard(right)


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
                if "fill" in fmt:
                    cell.fill.solid()
                    cell.fill.fore_color.rgb=RGBColor.from_string(fmt["fill"])
                if "border" in fmt:
                    color = str(RGBColor.from_string(fmt["border"]))
                    width = fmt.get("border_pt", .7)
                    if type(width) not in (int, float) or not 0 < width <= 12:
                        raise ValueError("border_pt must be a positive point width up to 12")
                    props = cell._tc.get_or_add_tcPr()
                    for pos, edge in enumerate(("lnL","lnR","lnT","lnB")):
                        for old in props.findall(qn("a:"+edge)):
                            props.remove(old)
                        line = element("a:"+edge, w=int(Pt(width)))
                        fill = element("a:solidFill")
                        fill.append(element("a:srgbClr", val=color))
                        line.append(fill)
                        props.insert(pos, line)
                for k in ("margin_left","margin_top","margin_right","margin_bottom"):
                    if k in fmt:
                        setattr(cell,k,Pt(fmt[k]))
                for para in cell.text_frame.paragraphs:
                    if "align" in fmt:
                        cell.vertical_anchor=MSO_ANCHOR.MIDDLE
                        para.alignment={"left":PP_ALIGN.LEFT,"center":PP_ALIGN.CENTER,"right":PP_ALIGN.RIGHT}[fmt["align"]]
                    if "line_pt" in fmt:
                        para.line_spacing=Pt(fmt["line_pt"])
                    for r in para.runs:
                        if "text_color" in fmt:
                            r.font.color.rgb=RGBColor.from_string(fmt["text_color"])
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
        if "font_family" in spec["style"]:
            adjust_text(obj, spec["style"])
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


def chart_details(graph, spec, source, values):
    """Apply only explicit matches to the reference; never infer a scale or units."""
    kind = spec["type"]
    axes = {"axis_titles","value_bounds","axis_color","tick_marks","grid_pt"}
    if kind == "pie" and (axes | {"gap_width","markers"}) & spec.keys():
        raise ValueError("pie charts have no axes, bar spacing or line markers")
    if "grid_pt" in spec:
        w=spec["grid_pt"]
        if type(w) not in (float,int) or not 0 < w <= 6:
            raise ValueError("invalid grid_pt")
        graph.value_axis.major_gridlines.format.line.width=Pt(w)
    if "axis_color" in spec or "tick_marks" in spec:
        for ax in (graph.category_axis,graph.value_axis):
            if "axis_color" in spec:
                ax.format.line.color.rgb=RGBColor.from_string(spec["axis_color"])
            if "tick_marks" in spec:
                if spec["tick_marks"] not in ("none","inside","outside","cross"):
                    raise ValueError("unsupported tick_marks")
                ax.major_tick_mark=getattr(XL_TICK_MARK,spec["tick_marks"].upper())
    if "value_bounds" in spec:
        if not isinstance(spec["value_bounds"],list) or len(spec["value_bounds"])!=2:
            raise ValueError("value_bounds needs [min, max]")
        lo,hi = spec["value_bounds"]
        if (not all(type(v) in (int,float) and math.isfinite(v) for v in (lo,hi))
                or lo >= hi or min(values) < lo or max(values) > hi
                or (kind in ("bar","column") and not lo <= 0 <= hi)):
            raise ValueError("value_bounds must contain every point and a bar chart's zero baseline")
        graph.value_axis.minimum_scale = lo
        graph.value_axis.maximum_scale = hi
    if "gap_width" in spec:
        gap=spec["gap_width"]
        if kind not in ("bar","column") or type(gap) is not int or not 0 <= gap <= 500:
            raise ValueError("gap_width is a bar or column percentage from 0 to 500")
        graph.plots[0].gap_width=gap
    if "markers" in spec:
        markers=spec["markers"]
        styles={s.name.lower():s for s in (XL_MARKER_STYLE.CIRCLE,XL_MARKER_STYLE.DIAMOND,
                XL_MARKER_STYLE.SQUARE,XL_MARKER_STYLE.TRIANGLE,XL_MARKER_STYLE.X,XL_MARKER_STYLE.PLUS)}
        if kind!="line" or not isinstance(markers,list) or len(markers)!=len(graph.series):
            raise ValueError("supply one marker per line series")
        for line,entry in zip(graph.series,markers):
            if not isinstance(entry,list) or len(entry)!=2 or not isinstance(entry[0],str):
                raise ValueError("each marker needs a style and size")
            name,pt=entry
            if name not in styles or type(pt) is not int or not 2 <= pt <= 72:
                raise ValueError("unsupported marker or size")
            line.marker.style=styles[name]
            line.marker.size=pt
            line.smooth=False
    if "legend_position" in spec:
        pos=spec["legend_position"]
        if pos not in ("top","bottom","left","right"):
            raise ValueError("unsupported legend_position")
        graph.has_legend=True
        graph.legend.position=getattr(XL_LEGEND_POSITION,pos.upper())
        graph.legend.include_in_layout=False
    def face(font):
        if "font_family" in spec:
            family=spec["font_family"]
            if not isinstance(family,str) or not family.strip():
                raise ValueError("supply a valid chart font family")
            font.name=family
            latin=font._rPr.find(qn("a:latin"))
            ea=font._rPr.find(qn("a:ea"))
            if ea is None:
                latin.addnext(element("a:ea",typeface=family))
            else:
                ea.set("typeface",family)
        if "font_color" in spec:
            font.color.rgb=RGBColor.from_string(spec["font_color"])
        if "font_pt" in spec:
            font.size=Pt(spec["font_pt"])
    if "font_family" in spec or "font_color" in spec:
        face(graph.font)
        if graph.has_legend:
            face(graph.legend.font)
        if kind!="pie":
            for ax in (graph.category_axis,graph.value_axis):
                face(ax.tick_labels.font)
        if graph.plots[0].has_data_labels:
            face(graph.plots[0].data_labels.font)
    if "axis_titles" in spec:
        if spec["axis_titles"] is not True:
            raise ValueError("axis_titles requires verified source titles")
        found=False
        for ax,key in ((graph.category_axis,"category_title"),(graph.value_axis,"value_title")):
            if key in source:
                title=source[key]
                if not isinstance(title,str) or not title.strip() or len(title.splitlines())!=1:
                    raise ValueError("axis title needs a nonblank source label")
                frame=ax.axis_title.text_frame
                frame.text=title
                face(frame.paragraphs[0].runs[0].font)
                found=True
        if not found:
            raise ValueError("axis titles must be in the verified data")


def chart_from_data(slide, spec):
    path=check_binding(spec["authority"])
    src=json.loads(path.read_text(encoding="utf-8"))
    if src.get("verification") not in ("verified","user-authority") or not src.get("source_locator"):
        raise ValueError("chart requires documented, non-inferred data")
    labels=src["categories"]
    if not labels or not all(isinstance(x,str) and x.strip() and not x.startswith("=") for x in labels):
        raise ValueError("invalid chart categories")
    data=CategoryChartData(number_format=spec.get("value_format","General"))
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
    values=[v for line in src["series"] for v in line["values"]]
    if spec["type"]=="pie" and (len(src["series"])!=1 or min(values)<0 or max(values)<=0):
        raise ValueError("pie requires one nonnegative series with a positive total")
    x,y,w,h=spec["box_emu"]
    if min(w,h)<=0 or min(x,y)<0:
        raise ValueError("invalid chart rectangle")
    obj=slide.shapes.add_chart(kind,x,y,w,h,data)
    obj.name=spec["name"]
    obj.chart.has_legend=len(src["series"])>1 or spec["type"]=="pie"
    obj.chart.has_title=False
    if spec["type"] in ("bar","column"):
        # Auto axes may start at 88% for a 90–93% comparison, exaggerating bar lengths.
        axis=obj.chart.value_axis
        if min(values)>=0:
            axis.minimum_scale=0
        elif max(values)<=0:
            axis.maximum_scale=0
        if spec["type"]=="bar":
            obj.chart.category_axis.reverse_order=True
        if spec.get("show_values"):
            plot=obj.chart.plots[0]
            plot.has_data_labels=True
            plot.data_labels.show_value=True
            plot.data_labels.number_format=spec.get("value_format","General")
            plot.data_labels.font.size=Pt(spec.get("font_pt",14))
    if "font_pt" in spec:
        obj.chart.font.size=Pt(spec["font_pt"])
    if "value_format" in spec and spec["type"]!="pie":
        obj.chart.value_axis.tick_labels.number_format=spec["value_format"]
    if "tick_step" in spec or "grid_color" in spec:
        if spec["type"]=="pie":
            raise ValueError("pie charts have no value axis")
        axis=obj.chart.value_axis
        if "tick_step" in spec:
            step=spec["tick_step"]
            if type(step) not in (float,int) or not math.isfinite(step) or step<=0:
                raise ValueError("tick_step must be a positive number in source units")
            axis.major_unit=step
        if "grid_color" in spec:
            axis.major_gridlines.format.line.color.rgb=RGBColor.from_string(spec["grid_color"])
    if "line_pt" in spec:
        if spec["type"]!="line" or not 0 < spec["line_pt"] <= 12:
            raise ValueError("line_pt is a positive width for line charts only (max 12 pt)")
        for line in obj.chart.series:
            line.format.line.width=Pt(spec["line_pt"])
    if "series_colors" in spec:
        parts=list(obj.chart.series[0].points if spec["type"]=="pie" else obj.chart.series)
        if len(parts)!=len(spec["series_colors"]):
            raise ValueError("supply one color per series (per slice for pie charts)")
        for item,color in zip(parts,spec["series_colors"]):
            rgb=RGBColor.from_string(color)
            if spec["type"]=="line":
                item.format.line.color.rgb=rgb
                item.marker.format.line.color.rgb=rgb
                item=item.marker
            item.format.fill.solid()
            item.format.fill.fore_color.rgb=rgb
    chart_details(obj.chart,spec,src,values)
    replace_objects(slide,obj,spec)
    return obj


def check_chart(graph, source, spec=None):
    """Compare the chart cache AND the editable sheet produced by CategoryChartData."""
    series=source["series"]
    labels=source["categories"]
    part=graph.part.chart_workbook.xlsx_part
    if (not part or [c.label for c in graph.plots[0].categories]!=labels
            or [s.name for s in graph.series]!=[s["name"] for s in series]
            or [list(s.values) for s in graph.series]!=[s["values"] for s in series]):
        raise ValueError("chart labels, series or values changed on reopen")
    with ZipFile(io.BytesIO(part.blob)) as z:
        strings=["".join(si.itertext()) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        sheet=ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    # Verify cell addresses as well as order; no extra spreadsheet dependency.
    expected={"A"+str(i):label for i,label in enumerate(labels,2)}
    for j,s in enumerate(series,2):
        col=""
        while j:
            j,digit=divmod(j-1,26)
            col=chr(65+digit)+col
        expected[col+"1"]=s["name"]
        expected.update({col+str(i):v for i,v in enumerate(s["values"],2)})
    cells={}
    for cell in sheet.iterfind(".//{*}c"):
        v=cell.findtext("{*}v")
        if v is None or cell.find("{*}f") is not None:
            raise ValueError("editable chart worksheet needs literal values")
        cells[cell.get("r")]=strings[int(v)] if cell.get("t")=="s" else float(v)
    if cells!=expected:
        raise ValueError("editable worksheet differs from approved data")
    if not spec:
        return
    if spec.get("axis_titles"):
        for ax,key in ((graph.category_axis,"category_title"),(graph.value_axis,"value_title")):
            if key in source and (not ax.has_title or ax.axis_title.text_frame.text!=source[key]):
                raise ValueError("axis title changed on reopen")
    if ("value_bounds" in spec and
            [graph.value_axis.minimum_scale,graph.value_axis.maximum_scale]!=spec["value_bounds"]):
        raise ValueError("value axis changed on reopen")
    if "markers" in spec and [[s.marker.style.name.lower(),s.marker.size] for s in graph.series]!=spec["markers"]:
        raise ValueError("line markers changed on reopen")
    if "gap_width" in spec and graph.plots[0].gap_width!=spec["gap_width"]:
        raise ValueError("bar gap changed on reopen")
    if "legend_position" in spec and (not graph.has_legend or graph.legend.position.name.lower()!=spec["legend_position"]):
        raise ValueError("legend position changed on reopen")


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
    if "contain_picture" in spec:
        if spec["contain_picture"] is not True or obj._element.tag != qn("p:pic") or any(
                (obj.crop_top,obj.crop_bottom,obj.crop_left,obj.crop_right)):
            raise ValueError("contain_picture needs an uncropped picture")
        w,h = obj.image.size
        scale = min(obj.width/w, obj.height/h)
        obj.left += (obj.width-round(w*scale))//2
        obj.top += (obj.height-round(h*scale))//2
        obj.width,obj.height = round(w*scale),round(h*scale)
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
    allowed = {"id", "dx_pt", "dy_pt", "font_family", "latin_font_family", "font_scale", "picture_outline", "contain_picture"}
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
    if plan.get("normalize_wide"):
        # Only expand a canvas slightly truncated by inches-to-EMU rounding.
        if not rounded_wide(prs.slide_width, prs.slide_height):
            raise ValueError("not a rounded-down widescreen deck")
        prs.slide_width = prs.slide_height * 16 // 9
    if len(prs.slides)!=len(plan["pages"]):
        raise ValueError("plan must cover all pages in order")
    math_checks={}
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
        for spec in page.get("inline_math",[]):
            inline_math(slide,spec,i)
        for spec in page.get("native_math",[]):
            math_checks[i,spec["id"]]=native_math.replace(slide,spec,i)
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
    if plan.get("normalize_wide") and check.slide_width*9 != check.slide_height*16:
        raise ValueError("widescreen dimensions changed on reopen")
    pages=[]
    for page,slide in zip(plan["pages"],check.slides):
        stats=inventory(slide,check.slide_height)
        if stats["title"]!=page["title"]:
            raise ValueError("changed title")
        for spec in page.get("inline_math",[]):
            if by_id(slide)[spec["ids"][0]].text != spec["text"]:
                raise ValueError("inline arithmetic changed on reopen")
        if page.get("native_math"):
            stats["verified_equations"]=len(page["native_math"])
            for spec in page["native_math"]:
                key=page["page"],spec["id"]
                check_binding(spec["authority"])
                obj=by_id(slide).get(spec["id"])
                if obj is None or native_math.signature(obj)!=math_checks[key]:
                    raise ValueError("equation or its bounds changed on reopen")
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
            check_chart(graph,source,spec)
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
