import json, os, pathlib, urllib.request, time, re, html
ROOT=pathlib.Path(__file__).resolve().parents[1]
PATH=ROOT/'dev/catalogs.js'
def key(s): return s.replace('\\_', '_')
def load_old():
    return json.loads(PATH.read_text(encoding='utf-8').strip().removeprefix('window.CATALOGS=').removesuffix(';'))
def plain(p,n,k): return ''.join(t['plain_text'] for t in p[n][k])
def select(p,n):
    v=p[n]['select']
    return v['name'] if v else None
def safe(s):
    if not s or len(s)>500 or re.search(r'[<>&"\x00-\x1f]',s): raise RuntimeError('Unsafe public text')
    return s
def build(old,pages,legacy,retired=None):
    retired=dict(retired or {})
    previous={key(r['id']):r for r in old}
    if len(previous)!=len(old) or len(legacy)!=615: raise RuntimeError('Invalid baseline')
    rows={}
    for page in pages:
        p=page['properties']
        ident=key(plain(p,'DriveファイルID','rich_text'))
        if not ident:
            if select(p,'公開可否')=='公開可': raise RuntimeError('Missing approved ID')
            continue
        if ident in rows: raise RuntimeError('Duplicate ID')
        rows[ident]=p
    if not (set(previous)|legacy|set(retired)).issubset(rows): raise RuntimeError('Missing known rows; no write')
    new=[]
    for ident in list(previous)+sorted(set(rows)-set(previous)):
        p=rows[ident]
        approval=select(p,'公開可否')
        if approval not in (None,'公開可','承認待ち','公開対象外'): raise RuntimeError('Invalid approval')
        if ident in previous and approval!='公開対象外' and approval!='公開可' and not (ident in legacy and approval is None): raise RuntimeError('Published row requires explicit exclusion')
        if ident in retired and approval!='公開可': continue
        if approval!='公開可' and not (ident in legacy and approval is None): continue
        title=plain(p,'カタログ名','title')
        maker=plain(p,'メーカー','rich_text')
        notes=plain(p,'備考','rich_text')
        if re.search(r'架空|共有テスト|公開対象外|TEST-\d',title+' '+maker+' '+notes,re.I): raise RuntimeError('Flagged public candidate')
        if not re.fullmatch(r'[A-Za-z0-9_-]+',ident): raise RuntimeError('Invalid ID')
        link=p['PDFリンク']['url']
        if not link or not re.fullmatch(r'https://drive\.google\.com/file/d/'+re.escape(ident)+r'/view(?:\?[^\s<>"&]*)?',link): raise RuntimeError('PDF link mismatch')
        if any(x['name']=='価格表' for x in p['資料種別']['multi_select']) and (ident not in previous or '価格表' not in previous[ident]['kinds']): raise RuntimeError('Price list requires review')
        if ident in previous:
            prior=previous[ident]
            out={k:prior[k] for k in ('id','title','maker','link')}
            if approval=='公開可':
                out['title']=safe(title)
                out['maker']=safe(maker)
        else:
            out={'id':retired.get(ident,ident),'title':safe(title),'maker':safe(maker),'link':'https://drive.google.com/file/d/'+ident+'/view'}
        for dest,src in [('fields','製品分野'),('parts','使用部位・対象'),('kinds','資料種別')]:
            out[dest]=[safe(x['name']) for x in p[src]['multi_select']]
        status=select(p,'状態')
        if status not in ('最新','旧版','要確認'): raise RuntimeError('Invalid status')
        out['status']=status
        size=p['ファイルサイズ（bytes）']['number']
        if type(size) is not int or size<=0: raise RuntimeError('Invalid size')
        out['size']=size
        new.append(out)
    return new
def main():
    old=load_old()
    legacy=set(json.loads((ROOT/'scripts/legacy_catalog_ids.json').read_text()))
    token=os.environ['NOTION_TOKEN']
    source=os.environ['NOTION_DATA_SOURCE_ID']
    if not token or not re.fullmatch(r'[a-fA-F0-9-]{36}',source): raise RuntimeError('Missing or invalid configuration')
    pages=[]; cursor=None; seen=set()
    while True:
        body={'page_size':100}
        if cursor: body['start_cursor']=cursor
        req=urllib.request.Request('https://api.notion.com/v1/data_sources/'+source+'/query',data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Notion-Version':'2025-09-03','Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=60) as response: result=json.load(response)
        pages.extend(result['results'])
        if not result['has_more']: break
        cursor=result['next_cursor']
        if not cursor or cursor in seen: raise RuntimeError('Invalid cursor')
        seen.add(cursor); time.sleep(.4)
    live=json.loads((ROOT/'live/catalogs.js').read_text(encoding='utf-8').strip().removeprefix('window.CATALOGS=').removesuffix(';'))
    if {key(r['id']):r for r in live}!={key(r['id']):r for r in old} or len(live)!=len(old): raise RuntimeError('App baselines differ; no write')
    ledger=ROOT/'scripts/retired_catalog_ids.json'
    retired=json.loads(ledger.read_text()) if ledger.exists() else {}
    if any(key(v)!=k for k,v in retired.items()): raise RuntimeError('Invalid retirement ledger')
    new=build(old,pages,legacy,retired)
    prev={key(r['id']):r for r in old}; nxt={key(r['id']):r for r in new}
    print('Validated approved rows:',len(new),'added:',len(nxt.keys()-prev.keys()),'removed:',len(prev.keys()-nxt.keys()),'changed:',sum(prev.get(k)!=v for k,v in nxt.items()))
    if os.getenv('SYNC_WRITE')=='1':
        tmp=PATH.with_suffix('.tmp')
        tmp.write_text('window.CATALOGS='+json.dumps(new,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
        tmp.replace(PATH)
        retired.update({k:prev[k]['id'] for k in prev.keys()-nxt.keys()})
        ledger.write_text(json.dumps(retired,ensure_ascii=False,sort_keys=True)+'\n',encoding='utf-8')
if __name__=='__main__': main()
