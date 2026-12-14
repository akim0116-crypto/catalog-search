import json, os, pathlib, urllib.request, time, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
path=ROOT/'dev/catalogs.js'
old=json.loads(path.read_text(encoding='utf-8').strip().removeprefix('window.CATALOGS=').removesuffix(';'))
def key(s): return s.replace('\\_', '_')
ids={key(r['id']) for r in old}
if len(ids)!=len(old) or len(old)<615: raise RuntimeError('Invalid baseline')
token=os.environ['NOTION_TOKEN']
source=os.environ['NOTION_DATA_SOURCE_ID']
rows={}
cursor=None
while True:
    body={'page_size':100}
    if cursor: body['start_cursor']=cursor
    req=urllib.request.Request('https://api.notion.com/v1/data_sources/'+source+'/query',data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Notion-Version':'2025-09-03','Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=60) as response: result=json.load(response)
    for page in result['results']:
        p=page['properties']
        ident=key(''.join(t['plain_text'] for t in p['DriveファイルID']['rich_text']))
        approval=p['公開可否']['select']
        approval=approval['name'] if approval else None
        if ident not in ids and approval!='公開可': continue
        if not ident or ident in rows: raise RuntimeError('Missing or duplicate approved ID')
        rows[ident]=p
    if not result['has_more']: break
    cursor=result['next_cursor']
    if not cursor: raise RuntimeError('Missing cursor')
    time.sleep(.4)
if not ids.issubset(rows): raise RuntimeError('Approved IDs missing; retaining baseline')
new=[]
def plain(p, name, kind):
    return ''.join(t['plain_text'] for t in p[name][kind])
for ident in list(dict.fromkeys(key(r['id']) for r in old))+sorted(set(rows)-ids):
    p=rows[ident]
    approval=p['公開可否']['select']
    approval=approval['name'] if approval else None
    if approval in ('承認待ち','公開対象外'):
        continue
    title=plain(p,'カタログ名','title')
    maker=plain(p,'メーカー','rich_text')
    notes=plain(p,'備考','rich_text')
    if re.search(r'架空|共有テスト|公開対象外|TEST-\\d',title+' '+maker+' '+notes,re.I):
        if ident in ids: raise RuntimeError('Existing record flagged for review')
        continue
    if ident in ids:
        out=dict(next(r for r in old if key(r['id'])==ident))
    else:
        if approval!='公開可': continue
        if not re.fullmatch(r'[A-Za-z0-9_-]+',ident) or not title or not maker:
            raise RuntimeError('Invalid new record')
        if any(x['name']=='価格表' for x in p['資料種別']['multi_select']):
            raise RuntimeError('New price list requires separate review')
        out={'id':ident,'title':title,'maker':maker,'link':'https://drive.google.com/file/d/'+ident+'/view'}
    for dest,src in [('fields','製品分野'),('parts','使用部位・対象'),('kinds','資料種別')]:
        out[dest]=[x['name'] for x in p[src]['multi_select']]
    status=p['状態']['select']
    if not status or status['name'] not in ('最新','旧版','要確認'): raise RuntimeError('Invalid status')
    out['status']=status['name']
    size=p['ファイルサイズ（bytes）']['number']
    if not isinstance(size,int) or size<=0: raise RuntimeError('Invalid size')
    out['size']=size
    new.append(out)
print('Validated approved rows:',len(new),'changed:',sum({key(r['id']):r for r in old}.get(key(r['id']))!=r for r in new),'removed:',len(ids-{key(r['id']) for r in new}))
if len(new)<615: raise RuntimeError('Removal requires separate review')
if os.getenv('SYNC_WRITE')=='1':
    tmp=path.with_suffix('.tmp')
    tmp.write_text('window.CATALOGS='+json.dumps(new,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
    tmp.replace(path)
