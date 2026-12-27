"""Render a semantic pass and assemble revision evidence after visual inspection."""
from __future__ import annotations
import argparse
import json
from collections import Counter
from pathlib import Path

from PIL import Image
from pptx import Presentation
from offline_prepare import check_binding, binding
from semantic_edit import inventory
from local_runtime import configure_cache, render_pages
from validate_delivery import pptx_info, compact_text


def review(record, dest, inspected=False):
    data=json.loads(record.read_text(encoding="utf-8"))
    if data.get("tool")!="ppt-gen.semantic-edit":
        raise ValueError("expected semantic pass record")
    before,after,plan_path=(check_binding(data[k]) for k in ("input","output","plan"))
    plan=json.loads(plan_path.read_text(encoding="utf-8"))
    if check_binding(plan["input"])!=before:
        raise ValueError("wrong base deck")
    for page in plan["pages"]:
        for source in page.get("charts",[])+page.get("tables",[]):
            check_binding(source["authority"])
        for spec in page.get("inline_math",[]):
            for key in ("authority","image","tex"):
                check_binding(spec[key])
    dest.mkdir(parents=True,exist_ok=True)
    configure_cache(dest/"render-cache")
    renders=[render_pages(f) for f in (before,after)]
    gate={"errors":[],"warnings":[],"metrics":{},"artifacts":[]}
    infos=[pptx_info(f,gate,role,False,None,None,None,.90)
           for f,role in ((before,"original_pptx"),(after,"revised_pptx"))]
    if gate["errors"]:
        raise ValueError(gate["errors"])
    count=len(data["pages"])
    if not count or any(not pages or len(pages)!=count for pages in renders) or count!=len(plan["pages"]):
        raise ValueError("incomplete slide set")
    book=Presentation(after)
    audit=[]
    sheet=None
    for i,(old,new,page) in enumerate(zip(infos[0].slides,infos[1].slides,plan["pages"])):
        current=inventory(book.slides[i],book.slide_height)
        if current!=data["pages"][i] or new.title!=old.title or page["title"]!=new.title:
            raise ValueError(f"page {i+1}: structure or title drift")
        def content(s):
            return Counter(compact_text(v) for v in s.visible_text.splitlines() if v.strip())
        expected = content(old)
        for spec in page.get("inline_math",[]):
            left, _, right = spec["ids"]
            for sid in (left, right):
                expected[compact_text(old.text_objects[f"shape-{sid}"])] -= 1
            expected[compact_text(spec["text"])] += 1
        for spec in page.get("tables",[])+page.get("charts",[]):
            for sid in spec.get("replace_ids",[]):
                for key,value in old.text_objects.items():
                    if key==f"shape-{sid}" or key.startswith(f"table:{sid}/"):
                        expected.subtract(compact_text(s) for s in value.splitlines() if s.strip())
        actual = content(new)
        if expected-actual or (not page.get("charts") and not page.get("tables") and actual!=expected):
            raise ValueError(f"page {i+1}: unexplained copy change: {list(expected-actual)[:3]}")
        with Image.open(renders[0][i]) as a, Image.open(renders[1][i]) as b:
            # An opt-in EMU rounding repair can add a single raster column.
            rounded = (plan.get("normalize_wide") and a.height == b.height
                       and b.width == a.width+1)
            if a.size!=b.size and not rounded:
                raise ValueError("render dimensions differ")
            img=Image.new("RGB",(a.width+b.width,a.height),"white")
            img.paste(a,(0,0))
            img.paste(b,(a.width,0))
        if sheet is None:
            sheet=Image.new("RGB",(img.width,img.height*count),"white")
        sheet.paste(img,(0,img.height*i))
        pair=dest/f"pair-{i+1:03}.png"
        if not inspected:
            if pair.exists():
                raise ValueError("use a fresh review folder")
            img.save(pair)
        else:
            with Image.open(pair) as previous:
                if previous.size!=img.size or previous.convert("RGB").tobytes()!=img.tobytes():
                    raise ValueError("comparison changed since review")
        if old.semantic_fingerprint!=new.semantic_fingerprint:
            audit.append(dict(id=f"semantic-{i+1}",page=i+1,object_id="page-object-relationships",
                request=page.get("request","Preserve content and improve editable object relationships"),
                expected_after=json.dumps(current,ensure_ascii=False),change_type="visual",
                before_slide_fingerprint=old.semantic_fingerprint,after_slide_fingerprint=new.semantic_fingerprint,
                claim_ids=page.get("claim_ids",[]),claim_not_applicable_reason="Object structure only; no new claim",
                unchanged_critical_fields=page.get("unchanged_critical_fields",[old.title]),
                status="passed",evidence=[binding(pair)]))
    contact=dest/"contact.png"
    if not inspected:
        if contact.exists():
            raise ValueError("choose a new directory")
        sheet.save(contact)
        return contact
    with Image.open(contact) as prev:
        if prev.size!=sheet.size or prev.convert("RGB").tobytes()!=sheet.tobytes():
            raise ValueError("contact sheet changed since review")
    changed={c["page"] for c in audit}
    unchanged=[dict(page=i+1,status="passed",fields=[v.title],evidence=[binding(dest/f"pair-{i+1:03}.png")])
               for i,v in enumerate(infos[0].slides) if i+1 not in changed]
    path=dest/"revision-checkpoints.json"
    with path.open("x",encoding="utf-8") as f:
        json.dump(dict(schema_version=1,original=binding(before),revised=binding(after),checkpoints=audit,
                       normalize_wide=plan.get("normalize_wide") is True,
                       unchanged_checks=unchanged,contact_sheet=binding(contact),semantic_record=binding(record)),
                  f,ensure_ascii=False,indent=2)
    return path


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("record",type=Path)
    cli.add_argument("dest",type=Path)
    cli.add_argument("--inspected",action="store_true",help="Only after checking every pair and testing edits")
    args=cli.parse_args()
    print(review(args.record,args.dest,args.inspected))
