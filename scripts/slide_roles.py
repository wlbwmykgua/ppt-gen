"""Shared OOXML heuristics for intake and final title/checkpoint resolution."""
import re

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
COUNTER = re.compile(r"(?:第\s*)?\d{1,3}(?:\s*[/／]\s*\d{1,3})?\s*页?", re.I)


def rounded_wide(width, height):
    """Only the <0.05 pt truncation from a rounded-down 13.333 inch width."""
    target, remainder = divmod(height * 16, 9)
    return width > 0 and remainder == 0 and 0 <= target - width <= 635


def lines(node):
    return [s for p in node.iter(A+"p")
            if (s := "".join(t.text or "" for t in p.iter(A+"t")).strip())]


def rect(node):
    tr = node.find("./*/"+A+"xfrm")
    if tr is None:
        tr = node.find(P+"xfrm")
    if tr is None:
        return None
    off, ext = tr.find(A+"off"), tr.find(A+"ext")
    if off is None or ext is None:
        return None
    return tuple(int(el.get(k, 0)) for el, k in ((off,"x"), (off,"y"), (ext,"cx"), (ext,"cy")))


def visible(root, scale=(1,1,0,0)):
    sx, sy, dx, dy = scale
    for node in root:
        if node.tag not in {P+k for k in ("sp", "pic", "cxnSp", "graphicFrame", "grpSp")}:
            continue
        nv = node.find("./*/"+P+"cNvPr")
        if nv is not None and nv.get("hidden","").lower() in ("1","true"):
            continue
        raw = rect(node)
        box = None
        if raw:
            x,y,w,h = raw
            box = (sx*x+dx, sy*y+dy, sx*w, sy*h)
        if node.tag == P+"grpSp":
            ch = node.find("./*/"+A+"xfrm/"+A+"chExt")
            off = node.find("./*/"+A+"xfrm/"+A+"chOff")
            child = scale
            if box and ch is not None and off is not None and int(ch.get("cx",0)) and int(ch.get("cy",0)):
                ax, ay = box[2]/int(ch.get("cx")), box[3]/int(ch.get("cy"))
                child = (ax,ay,box[0]-ax*int(off.get("x",0)),box[1]-ay*int(off.get("y",0)))
            yield from visible(node, child)
        else:
            yield node, nv, box


def shapes(root):
    tree = root.find(".//"+P+"spTree")
    return visible(tree if tree is not None else root)


def title_for(root, allowed=None, height=6858000):
    candidates = []
    if allowed is not None:
        allowed = {"".join(t.split()) for t in allowed}
    for node,nv,box in shapes(root):
        if node.tag != P+"sp":
            continue
        ph = node.find(".//"+P+"ph")
        role = ph.get("type","") if ph is not None else ""
        parts = lines(node)
        if not parts or role in ("dt","ftr","hdr","sldNum"):
            continue
        if allowed is not None and any("".join(t.split()) not in allowed for t in parts):
            continue
        text = " ".join(parts)
        name = nv.get("name","") if nv is not None else ""
        explicit = role in ("title","ctrTitle") or name.casefold() in ("slide-title","主标题","页面标题")
        if not explicit and (COUNTER.fullmatch(text) or not re.search(r"\w",text)):
            continue
        y = box[1] / max(1, height) if box else 0
        size = max((int(n.get("sz","0")) for n in node.iter() if n.tag in {A+"rPr", A+"defRPr"}),default=0)
        rank = (explicit, y <= .30, size, -y)
        candidates.append((rank, text, nv.get("id","") if nv is not None else ""))
    return max(candidates, key=lambda v:v[0], default=((), "", ""))[1:]


def classify(root, width, height):
    counts = {"native":0, "pictures":0, "coverage":0.0}
    text = []
    for node, nv, box in shapes(root):
        fraction = 0
        if box and width and height:
            x,y,w,h = box
            fraction = (max(0,min(width,x+w)-max(0,x))*max(0,min(height,y+h)-max(0,y)))/(width*height)
        if node.tag == P+"pic":
            counts["pictures"] += 1
            counts["coverage"] = max(counts["coverage"],fraction)
            continue
        content = lines(node)
        text.extend(content)
        if node.tag == P+"sp":
            if not content and fraction >= .90:
                continue
            if content and all(COUNTER.fullmatch(s) for s in content):
                continue
        counts["native"] += 1
    if root.find(".//"+P+"bg//"+A+"blip") is not None:
        counts.update(coverage=1.0)
    full = counts["coverage"] >= .90
    kind = "image" if full and not counts["native"] else "mixed" if full else "native"
    return kind, counts, text
