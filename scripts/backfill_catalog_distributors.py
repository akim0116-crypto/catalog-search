"""Conservative catalog distributor backfill. Dry run by default.
Run locally with existing Notion integration credentials; never commit output.
"""
import argparse
import json
import os
import re
import time
import urllib.request
import urllib.error
import uuid

REL = "発行元・取扱元マスター"
NOTE = "整理メモ"
DRIVE = "DriveファイルID"
# Only explicit, previously reviewed distributor wording.
RULE = re.compile(r"(?:取り扱い|取扱い|取扱元)は(啓愛義肢材料販売所|啓愛義肢材料販売|啓愛|田沢製作所|松本義肢製作所|松本義肢)[。]?$")
def norm(s):
    return str(uuid.UUID(s))
def plain(p, key, kind="rich_text"):
    return "".join(x["plain_text"] for x in p[key][kind])
def candidate(note):
    m = RULE.fullmatch(note.strip())
    if not m:
        return None
    s = m.group(1)
    return "啓愛義肢材料販売" if s.startswith("啓愛") else "松本義肢" if s.startswith("松本義肢") else s

def request(path, body=None, method=None):
    token = os.environ["NOTION_TOKEN"]
    req = urllib.request.Request("https://api.notion.com/v1/"+path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization":"Bearer "+token,"Notion-Version":"2025-09-03","Content-Type":"application/json"}, method=method)
    for attempt in range(5):
        time.sleep(.4)
        try:
            with urllib.request.urlopen(req,timeout=60) as res:
                return json.load(res)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 4:
                raise RuntimeError("Notion HTTP "+str(exc.code)) from None
            time.sleep(max(1,float(exc.headers.get("Retry-After","2"))))
def query(source):
    cursor=None
    seen=set()
    pages=[]
    while True:
        body={"page_size":100}
        if cursor: body["start_cursor"]=cursor
        r=request("data_sources/"+norm(source)+"/query",body)
        pages.extend(r["results"])
        if not r["has_more"]: break
        cursor=r["next_cursor"]
        if not cursor or cursor in seen: raise RuntimeError("Invalid cursor")
        seen.add(cursor)
    if not pages or len({p["id"] for p in pages})!=len(pages):
        raise RuntimeError("Empty or duplicate query")
    return pages
def plan(pages, masters):
    index={}
    for m in masters:
        p=m["properties"]
        if p["名称確認状況"]["select"] is None or p["名称確認状況"]["select"]["name"]!="確認済み": continue
        names=[plain(p,"会社名","title"),plain(p,"検索表示名")]
        names+=re.split(r"[;；]",plain(p,"別名・表記ゆれ"))
        for name in set(names):
            if name.strip(): index.setdefault(name.strip(),set()).add(norm(m["id"]))
    result=[]
    ids=set()
    for row in pages:
        p=row["properties"]
        drive=plain(p,DRIVE).replace(chr(92)+"_","_")
        if not drive or drive in ids: raise RuntimeError("Missing or duplicate Drive ID")
        ids.add(drive)
        if p[REL]["relation"] or p[REL].get("has_more"): continue
        note=plain(p,NOTE)
        name=candidate(note)
        if not name: continue
        matches=index.get(name,set())
        if len(matches)==1: result.append((norm(row["id"]),drive,note,next(iter(matches))))
    return result
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    source=os.environ["NOTION_DATA_SOURCE_ID"]
    master=os.environ["NOTION_COMPANY_DATA_SOURCE_ID"]
    pages=query(source)
    masters=query(master)
    changes=plan(pages,masters)
    print("Catalog rows:",len(pages),"Company rows:",len(masters),"Candidates:",len(changes))
    if not args.apply: return
    applied=[]
    for ident,drive,note,target in changes:
        current=request("pages/"+ident)["properties"]
        if current[REL]["relation"] or current[REL].get("has_more") or plain(current,NOTE)!=note or plain(current,DRIVE).replace(chr(92)+"_","_")!=drive:
            print("Skipped changed row")
            continue
        request("pages/"+ident,{"properties":{REL:{"relation":[{"id":target}]}}},"PATCH")
        applied.append((ident,target))
    final={norm(p["id"]):p["properties"] for p in query(source)}
    for ident,target in applied:
        if {norm(x["id"]) for x in final[ident][REL]["relation"]}!={target}: raise RuntimeError("Verification failed")
    print("Verified updates:",len(applied))
if __name__=="__main__": main()
