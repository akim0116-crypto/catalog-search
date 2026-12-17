"""Explicit manufacturer-note backfill; no inference from distributor names."""
import argparse
import os
import re
import unicodedata
from backfill_catalog_distributors import query, request, norm, plain, NOTE, DRIVE

REL="製造元マスター"
def canonical(s):
    return unicodedata.normalize("NFKC",s).strip().casefold()
def explicit(note):
    m=re.fullmatch(r"(?:製造元|製造メーカー)は[：: ]?([^。！？?、,;；\n]+)[。]?",note.strip())
    if not m or re.search(r"かな|と思|不明|要確認|推定|ではない",m.group(1)): return None
    return canonical(m.group(1))
def plan(pages,masters):
    index={}
    eligible=set()
    for m in masters:
        p=m["properties"]
        ident=norm(m["id"])
        names=[plain(p,"会社名","title"),plain(p,"検索表示名")]+re.split(r"[;；]",plain(p,"別名・表記ゆれ"))
        for name in names:
            if canonical(name): index.setdefault(canonical(name),set()).add(ident)
        if (p["名称確認状況"]["select"] or {}).get("name")=="確認済み" and "メーカー" in [x["name"] for x in p["企業区分"]["multi_select"]]:
            eligible.add(ident)
    ids=set()
    changes=[]
    for row in pages:
        p=row["properties"]
        drive=plain(p,DRIVE).replace(chr(92)+"_","_")
        if not drive or drive in ids: raise RuntimeError("Missing or duplicate Drive ID")
        ids.add(drive)
        if p[REL]["relation"] or p[REL].get("has_more"): continue
        note=plain(p,NOTE)
        matches=index.get(explicit(note),set())
        if len(matches)==1 and matches<=eligible:
            changes.append((norm(row["id"]),drive,note,next(iter(matches))))
    return changes
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    source=os.environ["NOTION_DATA_SOURCE_ID"]
    master=os.environ["NOTION_COMPANY_DATA_SOURCE_ID"]
    changes=plan(query(source),query(master))
    print("Manufacturer candidates:",len(changes))
    if not args.apply: return
    applied=[]
    for ident,drive,note,target in changes:
        p=request("pages/"+ident)["properties"]
        if p[REL]["relation"] or p[REL].get("has_more") or plain(p,NOTE)!=note or plain(p,DRIVE).replace(chr(92)+"_","_")!=drive: continue
        request("pages/"+ident,{"properties":{REL:{"relation":[{"id":target}]}}},"PATCH")
        applied.append((ident,target))
    final={norm(p["id"]):p["properties"] for p in query(source)}
    for ident,target in applied:
        if {norm(x["id"]) for x in final[ident][REL]["relation"]}!={target}: raise RuntimeError("Verification failed")
    print("Verified manufacturer updates:",len(applied))
if __name__=="__main__": main()
