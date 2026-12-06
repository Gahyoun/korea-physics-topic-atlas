"""Fetch OpenAlex references and venues. Commit each response to a daily/private database."""
from pathlib import Path
import requests,sys,time,json,sqlite3,threading,concurrent.futures as cf,zlib,os,hashlib
import pyarrow.parquet as pq
os.umask(0o077)
source,manifest=map(Path,sys.argv[1:3])
ids=sorted(set(pq.read_table(manifest,columns=['wid'])['wid'].to_pylist()))
conn=sqlite3.connect(source/'references.sqlite',check_same_thread=False)
conn.execute('create table if not exists batches(hash text primary key, utc text, usd real, query text, documents blob)')
seen={w for a, in conn.execute('select query from batches') for w in a.split('|')}
ids=[w for w in ids if w not in seen]
lock=threading.Lock(); sessions=threading.local(); halt=threading.Event()
key=os.getenv('OPENALEX_API_KEY')
def run(i):
 q='|'.join(ids[i:i+100])
 if not hasattr(sessions,'client'):sessions.client=requests.Session()
 for n in range(8):
  if halt.is_set():return
  if i==0 and not seen and (source/'cit0.json').is_file():
   response=json.loads((source/'cit0.json').read_bytes())
   if all(w['id'].split('/')[-1] in q.split('|') for w in response['results']):
    price=.0001;break
  try:
   args={'filter':'openalex:'+q,'per_page':100,'select':'id,primary_location,referenced_works'}
   if key:args['api_key']=key
   r=sessions.client.get('https://api.openalex.org/works',params=args,timeout=90,allow_redirects=False)
  except requests.RequestException:time.sleep(3);continue
  if r.status_code==429 and int(r.headers.get('Retry-After','1'))<80:
   time.sleep(max(int(r.headers.get('Retry-After','1')),3));continue
  if r.status_code>=500:time.sleep(n+1);continue
  if r.status_code!=200:halt.set();print(r.status_code,flush=True);return
  response=r.json();price=float(r.headers.get('X-RateLimit-Cost-USD','.0001'));break
 else:halt.set();return
 blob=zlib.compress(json.dumps(response['results']).encode(),3)
 with lock:
  conn.execute("insert into batches values(?,datetime('now'),?,?,?)",(hashlib.sha256(q.encode()).hexdigest(),price,q,blob))
  conn.commit()
  if price>.00011:halt.set()
  if i%5000==0:print(i,flush=True)
with cf.ThreadPoolExecutor(max_workers=5) as pool:list(pool.map(run,range(0,len(ids),100)))
print("HALT" if halt.is_set() else "DONE",conn.execute("select count(*),sum(usd) from batches").fetchone(),flush=True)
