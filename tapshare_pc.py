"""TapShare Flow for PC. Run: python tapshare_pc.py   (PC and phone on the same Wi-Fi)"""
import http.client, json, multiprocessing, os, secrets, shutil, socket, sys, tempfile, threading, time, uuid, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote, urlencode

VERSION = 'vDEV'
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
DPORT, KEY, ID, NAME = 8766, secrets.token_hex(4), secrets.token_hex(4), socket.gethostname()
HOST, STARTED = str(uuid.getnode()), time.time()  # HOST is the same for every copy on this computer
peers, files, remotes, lock = {}, {}, {}, threading.Lock()
approved, pending, answers = set(), {}, []  # approval is kept in memory only, so it is asked again every run
events, saving = [], set()  # events: join/leave notices for our window; saving: devices we asked to be saved by
last_pc = [time.time()]  # last time this computer's own window/tab polled (used to quit when it is closed)
CONF = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'TapShare')
SAVED_FILE = os.path.join(CONF, 'saved.json')
try:
    os.makedirs(CONF, exist_ok=True)
    with open(SAVED_FILE, encoding='utf-8') as _fh: saved = json.load(_fh)
    if not isinstance(saved, dict): saved = {}
except (OSError, ValueError):
    saved = {}  # saved devices: {computer id: name}. These connect without asking.

def persist():
    try:
        with open(SAVED_FILE, 'w', encoding='utf-8') as fh: json.dump(saved, fh)
    except OSError:
        pass
TMP = os.path.join(tempfile.gettempdir(), 'tapshare')
os.makedirs(TMP, exist_ok=True)
for _f in os.listdir(TMP):
    try: os.remove(os.path.join(TMP, _f))
    except OSError: pass

PAGE = r"""<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>TapShare Flow</title>
<style>
:root{--bg:#120e24;--card:#251f42;--ink:#f2efff;--mute:#bbb5d6;--pri:#8f75ff}
body{margin:0;background:var(--bg);color:var(--ink);font:16px "Segoe UI",system-ui,sans-serif;overflow:hidden}
main{max-width:460px;margin:auto;padding:24px;height:100vh;box-sizing:border-box;display:flex;flex-direction:column;gap:14px}
h1{margin:0;font-size:36px}p{margin:0;color:var(--mute)}
#peers{display:flex;gap:16px;min-height:96px;overflow-x:auto}
.peer{background:none;border:0;color:var(--ink);width:84px}.peer span{display:grid;place-items:center;width:64px;height:64px;margin:auto;border-radius:50%;background:var(--card);font-size:28px}
.peer.on span{background:var(--pri)}
#card{position:relative;flex:1;min-height:0;background:var(--card);border-radius:28px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:20px;margin-bottom:90px;touch-action:none;cursor:grab;transition:transform 1.4s cubic-bezier(.6,0,.3,1),opacity 1.4s;text-align:center;overflow-wrap:anywhere}
#card img{max-width:100%;max-height:60%;border-radius:16px}#card b{font-size:64px}a{color:var(--pri)}
.fly{transform:translateY(-120vh) scale(.2,1.8);opacity:0}
.x{position:absolute;top:14px;right:14px;width:40px;height:40px;padding:0;border:0;border-radius:50%;background:#0006;color:#fff;font-size:18px;cursor:pointer}
.x.spin::after{content:"";position:absolute;inset:-5px;border-radius:50%;border:3px solid transparent;border-top-color:var(--pri);animation:sp .8s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
.fab{position:fixed;right:24px;bottom:24px;width:64px;height:64px;border:0;border-radius:20px;background:var(--pri);color:#fff;font-size:32px;transition:.3s}
.open .fab{border-radius:32px;transform:rotate(45deg)}
menu{position:fixed;right:24px;bottom:96px;margin:0;padding:0;display:none;flex-direction:column;align-items:flex-end;gap:8px}
.open menu{display:flex}menu button{border:0;border-radius:28px;height:52px;padding:0 24px;background:var(--pri);color:#fff;font:600 16px inherit}
dialog{border:0;border-radius:28px;background:var(--card);color:var(--ink);padding:20px;width:min(340px,80vw)}
dialog p{color:var(--ink);margin-bottom:16px}
dialog::backdrop{background:#000b}textarea{box-sizing:border-box;width:100%;border:0;border-radius:16px;padding:12px;background:var(--bg);color:var(--ink);font:inherit;resize:none;margin-bottom:12px}
dialog button{border:0;border-radius:24px;padding:12px 22px;background:var(--pri);color:#fff;font:600 15px inherit}
h1{display:flex;align-items:center;gap:8px}
#lkb{background:none;border:0;color:var(--mute);font-size:22px;cursor:pointer;padding:0 4px;transition:transform .2s}
#lkb.up{transform:rotate(180deg)}
#lk{display:flex;flex-direction:column;gap:8px;background:var(--card);border-radius:16px;padding:12px 14px}
#lk[hidden]{display:none}
#lkurl{color:var(--ink);font-size:14px;user-select:all;overflow-wrap:anywhere}
#lkc{align-self:flex-start;border:0;border-radius:20px;padding:8px 16px;background:var(--pri);color:#fff;font-weight:600;font-size:14px;cursor:pointer}
.peer{position:relative}
.peer .dx{position:absolute;top:-4px;right:6px;width:22px;height:22px;border-radius:50%;background:#000c;color:#fff;font-style:normal;font-size:12px;line-height:22px;text-align:center;cursor:pointer}
#ctx{position:fixed;z-index:9;display:flex;flex-direction:column;background:var(--card);border-radius:16px;padding:6px;box-shadow:0 8px 24px #000a}
#ctx[hidden]{display:none}
#ctx button{background:none;border:0;color:var(--ink);text-align:left;padding:10px 16px;font-size:15px;border-radius:10px;cursor:pointer}
#ctx button:hover{background:var(--bg)}
#hold{position:relative;overflow:hidden;user-select:none;touch-action:none}
#hold::before{content:"";position:absolute;left:0;top:0;bottom:0;width:0;background:#fff5}
#hold.fill::before{width:100%;transition:width 2s linear}
#hold[hidden],#allow[hidden]{display:none}
</style>
<main><h1>TapShare <small style="font-size:14px;color:var(--mute)">%%VER%%</small><button id="lkb" aria-label="Phone link" aria-expanded="false">▾</button></h1>
<div id="lk" hidden><p>Open this link on your phone (same Wi-Fi):</p><p id="lkurl">%%URL%%</p><button id="lkc">Copy link</button></div>
<p id="status">Looking for other devices…</p>
<div id="peers"></div><div id="card"></div></main>
<div id="ctx" hidden></div>
<div id="ui"><menu><button id="bf">File</button><button id="bt">Text</button></menu><button class="fab" aria-label="Add">+</button></div>
<input type="file" id="pick" hidden>
<dialog id="box"><form method="dialog"><textarea id="msg" rows="5" aria-label="Message" placeholder="Type a message"></textarea><button value="ok">Add</button> <button value="no">Cancel</button></form></dialog>
<dialog id="ask"><form method="dialog"><p id="asktxt"></p><button id="allow" value="ok">Allow</button><button id="hold" type="button" hidden>Hold 2 sec to save</button> <button value="no">Deny</button></form></dialog>
<script>
const $=s=>document.querySelector(s),card=$('#card'),key=new URLSearchParams(location.search).get('k');
const id=Math.random().toString(36).slice(2),name=/Android|iPhone/.test(navigator.userAgent)?'Phone':'PC';
let item=null,to=null,busy=false,queue=[],asks=[],asking=false,sending=false,cancelled=false,ctl=null;
const conn={},kinds={},names={},waits={},held={},tried={};
const spin=()=>{const x=$('#x');if(x)x.classList.toggle('spin',sending)};
const ready=p=>!p.startsWith('r:')||kinds[p]!=='pc'||!!conn[p];
const say=t=>$('#status').textContent=t;
function show(it,got){
  card.replaceChildren();
  const add=(tag,props)=>card.appendChild(Object.assign(document.createElement(tag),props));
  if(!it){add('b',{textContent:'↑'});add('p',{textContent:'Press + to add, then swipe up'});return}
  if(it.type.startsWith('image/'))add('img',{src:it.url,draggable:false});
  if(it.text!=null)add('p',{textContent:it.text});else add('div',{textContent:it.name});
  if(!got)add('button',{id:'x',className:'x'+(sending?' spin':''),textContent:'✕',onclick:xclick});
  if(got){it.text!=null?add('button',{textContent:'Copy',onclick:()=>{const a=document.createElement('textarea');a.value=it.text;document.body.append(a);a.select();document.execCommand('copy');a.remove()}}):add('a',{textContent:'Save',href:it.url,download:it.name})}
}
function choose(blob,nm,text){item={blob,name:nm,type:blob.type||'application/octet-stream',text,url:URL.createObjectURL(blob)};show(item);say('Swipe up to send')}
$('.fab').onclick=()=>$('#ui').classList.toggle('open');
$('#bf').onclick=()=>{$('#ui').className='';$('#pick').click()};
$('#bt').onclick=()=>{$('#ui').className='';$('#msg').value='';$('#box').showModal()};
$('#box').onclose=()=>{const t=$('#msg').value;if($('#box').returnValue==='ok'&&t.trim())choose(new Blob([t],{type:'text/plain'}),'message.txt',t)};
$('#pick').onchange=e=>{const f=e.target.files[0];if(f)choose(f,f.name);e.target.value=''};
document.ondragover=e=>e.preventDefault();
document.ondrop=e=>{e.preventDefault();const f=e.dataTransfer.files[0];if(f)choose(f,f.name)};
function waitConn(pid){
  return new Promise(res=>{waits[pid]=res;setTimeout(()=>{if(waits[pid]===res){delete waits[pid];res(false)}},60000)})
}
async function connect(pid,pname){
  if(ready(pid))return true;
  say('Asking '+pname+' to allow this…');
  const w=waitConn(pid);
  try{
    const r=await fetch('/connect?'+new URLSearchParams({k:key,to:pid,id}),{method:'POST'});
    if(!r.ok)throw await r.text()
  }catch(e){delete waits[pid];throw typeof e==='string'&&e.length<90?e:'Could not reach that device'}
  return await w
}
async function pickPeer(p){
  to=p.id;held[p.id]=false;
  try{await connect(p.id,p.name)}catch(e){to=null;say(e)}
}
async function disconnect(p){
  held[p.id]=true;delete conn[p.id];if(to===p.id)to=null;say('Disconnected from '+p.name);
  try{await fetch('/disconnect?'+new URLSearchParams({k:key,to:p.id}),{method:'POST'})}catch{}
}
async function saveDev(p){
  say('Asking '+p.name+' to save this computer…');
  try{
    const r=await fetch('/save?'+new URLSearchParams({k:key,to:p.id,id}),{method:'POST'});
    if(!r.ok){const t=await r.text();say(t.length<90?t:'Could not ask that device')}
  }catch{say('Could not reach that device')}
}
async function forget(p){
  try{await fetch('/forget?'+new URLSearchParams({k:key,host:p.host}),{method:'POST'})}catch{}
  say('Removed '+p.name+' from saved devices')
}
function openMenu(e,p){
  e.preventDefault();
  if(!p.id.startsWith('r:')||p.kind!=='pc'||!p.host)return;
  const m=$('#ctx');m.replaceChildren();
  const add=(t,f)=>m.appendChild(Object.assign(document.createElement('button'),{textContent:t,onclick:()=>{m.hidden=true;f()}}));
  if(p.saved)add('Forget device',()=>forget(p));else add('Save device',()=>saveDev(p));
  m.style.left=Math.min(e.clientX,innerWidth-190)+'px';m.style.top=Math.min(e.clientY,innerHeight-70)+'px';m.hidden=false
}
document.addEventListener('click',e=>{if(!e.target.closest('#ctx'))$('#ctx').hidden=true});
$('#lkb').onclick=()=>{const h=$('#lk').hidden=!$('#lk').hidden;$('#lkb').classList.toggle('up',!h);$('#lkb').setAttribute('aria-expanded',String(!h))};
$('#lkc').onclick=()=>{const a=document.createElement('textarea');a.value=$('#lkurl').textContent;document.body.append(a);a.select();document.execCommand('copy');a.remove();say('Link copied')};
let ht=null;
function holdEnd(){clearTimeout(ht);ht=null;$('#hold').classList.remove('fill')}
$('#hold').onpointerdown=e=>{e.preventDefault();holdEnd();$('#hold').classList.add('fill');ht=setTimeout(()=>{holdEnd();$('#ask').close('ok')},2000)};
['onpointerup','onpointerleave','onpointercancel'].forEach(k=>{$('#hold')[k]=holdEnd});
function xclick(){
  if(sending){cancelled=true;if(ctl)ctl.abort();const w=waits[to];if(w){delete waits[to];w(false)};return}
  item=null;show();say('Removed')
}
function nextAsk(){
  if(asking||!asks.length)return;
  asking=true;const r=asks.shift(),sv=r.kind==='save';
  $('#asktxt').textContent=sv?r.name+' wants to be saved. Saved computers connect to each other without asking. Hold the button for 2 seconds to allow.':r.name+' wants to connect and send you files.';
  $('#allow').hidden=sv;$('#hold').hidden=!sv;holdEnd();
  $('#ask').returnValue='';
  $('#ask').onclose=async()=>{
    holdEnd();
    const yes=$('#ask').returnValue==='ok'?1:0;
    if(yes&&!sv){conn['r:'+r.from]=true;to='r:'+r.from;held['r:'+r.from]=false}
    try{await fetch('/answer?'+new URLSearchParams({k:key,rid:r.id,ok:yes}),{method:'POST'})}catch{}
    say(sv?(yes?'Saved '+r.name+' ✓':'Did not save '+r.name):(yes?'Allowed ':'Denied ')+r.name);asking=false;nextAsk()
  };
  $('#ask').showModal()
}
let y=null;
card.onpointerdown=e=>{if(!e.target.closest('a,button'))y=e.clientY};
onpointerup=async e=>{
  if(y===null)return;const up=y-e.clientY;y=null;
  if(up<60||!item||busy)return;
  if(!to)return say('Pick a device first');
  busy=true;sending=true;cancelled=false;spin();
  const target=to;
  try{
    if(!ready(target)&&!await connect(target,names[target]||'that device'))throw cancelled?'Cancelled':'They did not allow it';
    if(cancelled)throw 'Cancelled';
    say('Sending…');
    ctl=new AbortController();
    const q=new URLSearchParams({k:key,to:target,name:item.name,type:item.type,text:item.text!=null?1:''});
    const r=await fetch('/send?'+q,{method:'POST',body:item.blob,signal:ctl.signal});
    if(!r.ok){if(r.status===403)delete conn[target];throw await r.text()}
    card.classList.add('fly');await new Promise(z=>setTimeout(z,1500));
    item=null;card.style.transition='none';card.classList.remove('fly');show();card.offsetHeight;card.style.transition='';say('Sent ✓')
  }catch(e){say(cancelled||(e&&e.name==='AbortError')?'Cancelled':typeof e==='string'&&e.length<90?e:'Could not send. Try again')}
  sending=false;ctl=null;busy=false;spin()
};
async function arrive(m){
  const url='/file/'+m.id+'?k='+key,it={...m,url};
  if(m.isText)it.text=await(await fetch(url)).text();
  card.style.transition='none';card.classList.add('fly');show(it,true);card.offsetHeight;card.style.transition='';card.classList.remove('fly');
  item=null;say('Received '+(m.isText?'a message':m.name))
}
async function poll(){
  try{
    const d=await(await fetch('/poll?'+new URLSearchParams({k:key,id,name}))).json();
    d.peers.forEach(p=>{kinds[p.id]=p.kind;names[p.id]=p.name});
    if(!d.peers.some(p=>p.id===to))to=d.peers.length===1?d.peers[0].id:null;
    d.answers.forEach(a=>{
      if(a.saved){say(a.ok?'Saved '+a.name+' ✓':a.name+' did not allow saving');return}
      const pid='r:'+a.id;conn[pid]=a.ok;if(!a.ok&&to===pid)to=null;const w=waits[pid];if(w){delete waits[pid];w(a.ok)}
      say(a.ok?'Connected to '+a.name+' ✓':a.name+' said no')
    });
    d.events.forEach(ev=>{
      const pid='r:'+ev.id;
      if(ev.t==='join'){conn[pid]=true;held[pid]=false;say(ev.name+' connected ✓')}
      else if(ev.t==='bye'){delete conn[pid];held[pid]=true;if(to===pid)to=null;say(ev.name+' disconnected')}
      else if(ev.t==='unsaved')say(ev.name+' removed this computer from its saved devices')
    });
    asks.push(...d.requests);nextAsk();
    d.peers.forEach(p=>{
      if(p.saved&&p.kind==='pc'&&p.id.startsWith('r:')&&!conn[p.id]&&!held[p.id]&&!(tried[p.id]>Date.now()-15000)){tried[p.id]=Date.now();connect(p.id,p.name).catch(()=>{})}
    });
    $('#peers').replaceChildren(...d.peers.map(p=>{
      const b=document.createElement('button');
      b.className='peer'+(p.id===to&&ready(p.id)?' on':'');
      b.innerHTML='<span>'+(p.kind==='phone'?'📱':'💻')+'</span>';
      if(conn[p.id]&&p.id.startsWith('r:')){const x=document.createElement('i');x.className='dx';x.title='Disconnect';x.textContent='✕';x.onclick=e=>{e.stopPropagation();disconnect(p)};b.append(x)}
      b.append(p.name+(conn[p.id]?' ✓':'')+(p.saved?' ★':''));
      b.onclick=()=>pickPeer(p);b.oncontextmenu=e=>openMenu(e,p);return b
    }));
    queue.push(...d.items);
    if(queue.length&&!busy){busy=true;await arrive(queue.shift());busy=false}
  }catch{busy=false;say('Lost the PC. Is TapShare still running?')}
  setTimeout(poll,700)
}
show();poll();
</script>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, body, kind, code=200, extra=()):
        try:
            self.send_response(code)
            for k, v in (('Content-Type', kind), ('Content-Length', str(len(body))), *extra):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass  # the other side hung up (for example it cancelled)

    def query(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        return u.path, q, q.get('k') == KEY

    def do_GET(self):
        path, q, ok = self.query()
        if not ok:
            return self.reply(b'Use the link shown on the PC', 'text/plain', 403)
        if path == '/':
            return self.reply(PAGE.replace('%%URL%%', URL).replace('%%VER%%', VERSION).encode(), 'text/html; charset=utf-8')
        if path == '/poll':
            with lock:
                now = time.time()
                me = peers.setdefault(q['id'], {'items': []})
                me.update(seen=now, name=q.get('name', 'Device'))
                if me['name'] == 'PC': last_pc[0] = now
                # this computer's own windows/tabs are never shown to itself; phones see ONE entry for it, under its real name
                others = [{'id': i, 'name': p['name'], 'kind': 'phone'} for i, p in peers.items() if i != q['id'] and p['name'] != 'PC' and now - p['seen'] < 5]
                pcs = [(p['seen'], i) for i, p in peers.items() if i != q['id'] and p['name'] == 'PC' and now - p['seen'] < 5]
                if me['name'] != 'PC' and pcs:
                    others.insert(0, {'id': max(pcs)[1], 'name': NAME, 'kind': 'pc'})
                # other devices: one entry per address (the newest copy), however many copies are running there
                for k in [k for k, r in remotes.items() if now - r['seen'] > 30]: del remotes[k]
                best = {}
                for i, r in remotes.items():
                    if now - r['seen'] < 7 and (r['ip'] not in best or r['started'] > remotes[best[r['ip']]]['started']):
                        best[r['ip']] = i
                others += [{'id': 'r:' + i, 'name': remotes[i]['name'], 'kind': remotes[i]['kind'], 'host': remotes[i].get('host', ''),
                            'saved': bool(remotes[i].get('host')) and remotes[i]['host'] in saved} for i in best.values()]
                items, me['items'] = me['items'], []
                mine = [a for a in answers if a['by'] == q['id']]
                answers[:] = [a for a in answers if a['by'] != q['id']]
                reqs, evs = [], []
                if me['name'] == 'PC':
                    for r in pending.values():
                        if not r['shown']:
                            r['shown'] = True
                            reqs.append({'id': r['id'], 'name': r['name'], 'from': r['from'], 'kind': r['kind']})
                    evs = events[:]
                    events.clear()
            out = {'peers': others, 'items': items, 'requests': reqs, 'events': evs,
                   'answers': [{'id': a['id'], 'name': a['name'], 'ok': a['ok'], 'saved': a.get('saved', False)} for a in mine]}
            return self.reply(json.dumps(out).encode(), 'application/json')
        f = files.get(path.rsplit('/', 1)[-1])
        if not f:
            return self.reply(b'Not found', 'text/plain', 404)
        self.send_response(200)
        self.send_header('Content-Type', f[1])
        self.send_header('Content-Length', str(os.path.getsize(f[2])))
        self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(f[0]))
        self.end_headers()
        try:
            with open(f[2], 'rb') as fh:
                shutil.copyfileobj(fh, self.wfile, 1 << 18)
        except OSError:
            pass

    def save(self, size):
        """Stream the request body to a temp file (no whole-file buffering in RAM)."""
        fid = secrets.token_hex(8)
        path = os.path.join(TMP, fid)
        left = size
        with open(path, 'wb') as fh:
            try:
                while left > 0:
                    chunk = self.rfile.read(min(1 << 18, left))
                    if not chunk: break
                    fh.write(chunk); left -= len(chunk)
            except OSError:
                pass
        if left > 0:  # the sender cancelled part-way: throw the partial file away
            try: os.remove(path)
            except OSError: pass
            return None
        return fid

    def drain(self, left):
        try:
            while left > 0:
                chunk = self.rfile.read(min(1 << 18, left))
                if not chunk: break
                left -= len(chunk)
        except OSError:
            pass

    def relay(self, r, size, qs):
        """Pipe the body straight on to another device as it arrives. Returns an error text or None."""
        left = size
        try:
            c = http.client.HTTPConnection(r['ip'], r['port'], timeout=60)
            c.putrequest('POST', '/inbox?' + qs)
            c.putheader('Content-Length', str(size)); c.putheader('Content-Type', 'application/octet-stream')
            c.endheaders()
            while left > 0:
                chunk = self.rfile.read(min(1 << 18, left))
                if not chunk: break
                c.send(chunk); left -= len(chunk)
            if left > 0:  # the sender cancelled: hang up so the other computer discards the partial file
                c.close()
                return 'Cancelled'
            resp = c.getresponse(); body = resp.read().decode('utf-8', 'replace'); c.close()
            if resp.status == 403: return 'FORBIDDEN'
            return None if resp.status == 200 else (body or 'They refused it')
        except (OSError, http.client.HTTPException):
            self.drain(left)  # let the browser finish its upload so it can read our message
            return 'Could not reach that device. Is TapShare open there?'

    def do_POST(self):
        path, q, ok = self.query()
        size = int(self.headers.get('Content-Length', 0))
        open_paths = ('/inbox', '/request', '/reply', '/saveask', '/savereply', '/bye', '/unsaveme')
        key_paths = ('/send', '/connect', '/answer', '/save', '/forget', '/disconnect')
        if size > 4_000_000_000 or not (path in open_paths or (ok and path in key_paths)):
            return self.reply(b'No', 'text/plain', 400)
        if path in ('/request', '/saveask'):  # another computer asks to connect to us, or to be saved by us
            fr, host, kind = q.get('from', ''), q.get('host', ''), 'save' if path == '/saveask' else 'connect'
            base = {'from': fr, 'by': q.get('by', ''), 'name': q.get('name', 'A computer'), 'host': host,
                    'ip': self.client_address[0], 'port': int(q.get('port') or 0), 'kind': kind}
            if kind == 'connect' and host and host in saved:  # a saved device connects without any popup
                with lock:
                    approved.add(fr)
                    events.append({'t': 'join', 'id': fr, 'name': base['name']})
                notify(base, True)
                return self.reply(b'ok', 'text/plain')
            with lock:
                for k in [k for k, v in pending.items() if v['from'] == fr and v['kind'] == kind]: del pending[k]
                rid = secrets.token_hex(4)
                pending[rid] = {**base, 'id': rid, 'shown': False}
            return self.reply(b'ok', 'text/plain')
        if path == '/savereply':  # the other computer answered our "save this device" request
            ok_ = q.get('ok') == '1'
            with lock:
                if q.get('from', '') not in saving:
                    return self.reply(b'No', 'text/plain', 400)
                saving.discard(q.get('from', ''))
                if ok_ and q.get('host'):
                    saved[q['host']] = q.get('name', 'Device'); persist()
                answers.append({'by': q.get('by', ''), 'id': q.get('from', ''), 'name': q.get('name', 'Device'), 'ok': ok_, 'saved': True})
            return self.reply(b'ok', 'text/plain')
        if path == '/bye':  # the other computer disconnected from us
            with lock:
                approved.discard(q.get('from', ''))
                events.append({'t': 'bye', 'id': q.get('from', ''), 'name': q.get('name', 'Device')})
            return self.reply(b'ok', 'text/plain')
        if path == '/unsaveme':  # the other computer removed us from its saved devices, so we remove it too
            with lock:
                gone = saved.pop(q.get('host', ''), None)
                if gone is not None:
                    persist()
                    events.append({'t': 'unsaved', 'id': q.get('from', ''), 'name': q.get('name', gone)})
            return self.reply(b'ok', 'text/plain')
        if path == '/save':  # our window asks a remote computer to save us
            to = q.get('to', '')
            r = remotes.get(to[2:]) if to.startswith('r:') else None
            if not r or not r.get('host'):
                return self.reply(b'That computer needs the newest TapShare to be saved', 'text/plain', 404)
            saving.add(to[2:])
            try:
                c = http.client.HTTPConnection(r['ip'], r['port'], timeout=8)
                c.request('POST', '/saveask?' + urlencode({'from': ID, 'name': NAME, 'host': HOST, 'port': PORT, 'by': q.get('id', '')}))
                st = c.getresponse(); st.read(); c.close()
            except (OSError, http.client.HTTPException):
                saving.discard(to[2:])
                return self.reply(b'Could not reach that device. Is TapShare open there?', 'text/plain', 502)
            if st.status != 200:
                saving.discard(to[2:])
                return self.reply(b'That computer needs the newest TapShare to be saved', 'text/plain', 502)
            return self.reply(b'ok', 'text/plain')
        if path == '/forget':  # remove a saved device here and tell that computer to remove us
            host = q.get('host', '')
            with lock:
                saved.pop(host, None); persist()
                targets = [r for r in remotes.values() if r.get('host') == host]
            for r in targets:
                try:
                    c = http.client.HTTPConnection(r['ip'], r['port'], timeout=5)
                    c.request('POST', '/unsaveme?' + urlencode({'host': HOST, 'from': ID, 'name': NAME}))
                    c.getresponse().read(); c.close()
                except (OSError, http.client.HTTPException):
                    pass
            return self.reply(b'ok', 'text/plain')
        if path == '/disconnect':  # our window disconnects from a remote computer
            to = q.get('to', '')
            with lock: approved.discard(to[2:])
            r = remotes.get(to[2:]) if to.startswith('r:') else None
            if r:
                try:
                    c = http.client.HTTPConnection(r['ip'], r['port'], timeout=5)
                    c.request('POST', '/bye?' + urlencode({'from': ID, 'name': NAME}))
                    c.getresponse().read(); c.close()
                except (OSError, http.client.HTTPException):
                    pass
            return self.reply(b'ok', 'text/plain')
        if path == '/reply':  # the other computer answered our connection request
            with lock:
                answers.append({'by': q.get('by', ''), 'id': q.get('from', ''), 'name': q.get('name', 'Device'), 'ok': q.get('ok') == '1'})
                if q.get('ok') == '1': approved.add(q.get('from', ''))  # allowing us also lets them send to us, no second invite needed
            return self.reply(b'ok', 'text/plain')
        if path == '/connect':  # our own window asks a remote computer to allow us
            to = q.get('to', '')
            r = remotes.get(to[2:]) if to.startswith('r:') else None
            if not r:
                return self.reply(b'That device is gone', 'text/plain', 404)
            try:
                c = http.client.HTTPConnection(r['ip'], r['port'], timeout=8)
                c.request('POST', '/request?' + urlencode({'from': ID, 'name': NAME, 'port': PORT, 'by': q.get('id', ''), 'host': HOST}))
                st = c.getresponse(); st.read(); c.close()
            except (OSError, http.client.HTTPException):
                return self.reply(b'Could not reach that device. Is TapShare open there?', 'text/plain', 502)
            if st.status != 200:  # an older TapShare has no approval step: let it through
                with lock:
                    answers.append({'by': q.get('id', ''), 'id': to[2:], 'name': r['name'], 'ok': True})
            return self.reply(b'ok', 'text/plain')
        if path == '/answer':  # the person here pressed Allow or Deny
            with lock:
                req = pending.pop(q.get('rid', ''), None)
            if req:
                allow = q.get('ok') == '1'
                if req['kind'] == 'save':
                    if allow and req['host']:
                        with lock:
                            saved[req['host']] = req['name']; persist()
                    notify_save(req, allow)
                else:
                    if allow: approved.add(req['from'])
                    notify(req, allow)
            return self.reply(b'ok', 'text/plain')
        name, kind, text = q.get('name', 'file'), q.get('type', 'application/octet-stream'), bool(q.get('text'))
        if path == '/inbox':  # another PC or a phone on the LAN sent us something
            fr = q.get('from')
            if fr and fr not in approved:
                self.drain(size)
                return self.reply(b'Allow this device on the other computer first', 'text/plain', 403)
            with lock:
                now = time.time()
                targets = [i for i, p in peers.items() if now - p['seen'] < 5]
            if not targets:
                self.drain(size)
                return self.reply(b'Open TapShare in a browser on that PC', 'text/plain', 409)
            fid = self.save(size)
            if fid is None: return
            deliver(targets, name, kind, fid, text)
            return self.reply(b'ok', 'text/plain')
        to = q.get('to', '')
        if to.startswith('r:'):  # forward to another PC or a phone
            r = remotes.get(to[2:])
            if not r:
                self.drain(size)
                return self.reply(b'That device is gone', 'text/plain', 404)
            err = self.relay(r, size, urlencode({'name': name, 'type': kind, 'text': 1 if text else '', 'from': ID}))
            if err == 'FORBIDDEN':
                return self.reply(b'Allow this device on the other computer first', 'text/plain', 403)
            if err:
                return self.reply(err.encode(), 'text/plain', 502)
        elif to in peers:
            fid = self.save(size)
            if fid is None: return
            deliver([to], name, kind, fid, text)
        else:
            return self.reply(b'No', 'text/plain', 400)
        self.reply(b'ok', 'text/plain')

def notify(req, allow):
    """Tell the computer that asked whether the person here said yes or no."""
    try:
        c = http.client.HTTPConnection(req['ip'], req['port'], timeout=5)
        c.request('POST', '/reply?' + urlencode({'from': ID, 'name': NAME, 'ok': 1 if allow else 0, 'by': req['by']}))
        c.getresponse().read(); c.close()
    except (OSError, http.client.HTTPException):
        pass

def notify_save(req, allow):
    """Tell the computer that asked to be saved whether the person here confirmed."""
    try:
        c = http.client.HTTPConnection(req['ip'], req['port'], timeout=5)
        c.request('POST', '/savereply?' + urlencode({'from': ID, 'name': NAME, 'host': HOST, 'ok': 1 if allow else 0, 'by': req['by']}))
        c.getresponse().read(); c.close()
    except (OSError, http.client.HTTPException):
        pass

def deliver(targets, name, kind, fid, text):
    files[fid] = (name, kind, os.path.join(TMP, fid))
    with lock:
        for t in targets:
            peers[t]['items'].append({'id': fid, 'name': name, 'type': kind, 'isText': text})

def beacon(ip):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    msg = json.dumps({'app': 'tapshare', 'id': ID, 'name': NAME, 'port': PORT, 'kind': 'pc', 'host': HOST, 'started': STARTED}).encode()
    while True:
        for dest in {'255.255.255.255', ip.rsplit('.', 1)[0] + '.255'}:
            try: s.sendto(msg, (dest, DPORT))
            except OSError: pass
        time.sleep(2)

def local_ips():
    """Every address that belongs to this machine, so we can ignore TapShare copies running on it."""
    ips = {'127.0.0.1'}
    try: ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError: pass
    try:
        t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        t.connect(('10.255.255.255', 1)); ips.add(t.getsockname()[0]); t.close()
    except OSError: pass
    return ips

def is_mine(ip):
    """True if this address belongs to this computer: the OS only lets us bind to our own addresses."""
    t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        t.bind((ip, 0))
        return True
    except OSError:
        return False
    finally:
        t.close()

def listen():
    mine = local_ips()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('', DPORT))
    while True:
        data, (ip, _) = s.recvfrom(2048)
        if ip in mine or is_mine(ip): continue  # a beacon from this same computer is never another device
        try:
            m = json.loads(data)
            if m['app'] != 'tapshare' or m['id'] == ID or m.get('host') == HOST: continue
            with lock: remotes[m['id']] = {'name': m['name'], 'ip': ip, 'port': int(m['port']), 'kind': m.get('kind', 'pc'), 'host': str(m.get('host', '')), 'started': float(m.get('started', 0)), 'seen': time.time()}
        except (ValueError, KeyError, TypeError): pass

INFO = {'url': ''}

def single_instance():
    """Only one TapShare per computer. A second launch just opens the first one's page and exits."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(('127.0.0.1', 8767)); s.listen(5)
    except OSError:
        try:
            c = socket.create_connection(('127.0.0.1', 8767), timeout=2)
            url = c.recv(512).decode(); c.close()
            if url: webbrowser.open(url)
        except OSError: pass
        sys.exit(0)
    def serve():
        while True:
            try:
                c, _ = s.accept(); c.sendall(INFO['url'].encode()); c.close()
            except OSError: pass
    threading.Thread(target=serve, daemon=True).start()
    return s

def watchdog():
    """Browser mode has no window to close, so quit when the tab has been gone for 3 minutes."""
    while True:
        time.sleep(5)
        if time.time() - last_pc[0] > 180: os._exit(0)

if __name__ == '__main__':
    multiprocessing.freeze_support()  # stops the packaged .exe from re-launching itself and creating duplicate copies
    _guard = single_instance()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
    except OSError:
        ip = '127.0.0.1'
    class Server(ThreadingHTTPServer):
        allow_reuse_address = os.name != 'nt'
    server = None
    for p in [PORT] + list(range(8765, 8801)):  # stay inside the range the firewall rule allows
        try:
            server = Server(('0.0.0.0', p), H); PORT = p
            break
        except OSError:
            continue
    if server is None:
        server = Server(('0.0.0.0', 0), H)
        PORT = server.server_address[1]
    URL = f'http://{ip}:{PORT}/?k={KEY}'
    threading.Thread(target=listen, daemon=True).start()
    threading.Thread(target=beacon, args=(ip,), daemon=True).start()
    print(f'\nOther PCs running TapShare appear automatically.\nPhone link:  {URL}\nClose this window to stop.\n')
    local = f'http://127.0.0.1:{PORT}/?k={KEY}'
    INFO['url'] = local
    try:
        import webview
    except ImportError:  # running the .py without pywebview installed
        threading.Thread(target=watchdog, daemon=True).start()
        webbrowser.open(local)
        server.serve_forever()
    else:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            webview.settings['ALLOW_DOWNLOADS'] = True
            webview.create_window('TapShare ' + VERSION, local, width=480, height=820, min_size=(380, 600),
                                  background_color='#120e24', text_select=True)
            webview.start()
            os._exit(0)  # window closed: end every thread and process of this app
        except Exception as err:  # no app window possible (e.g. WebView2 missing): use the browser, quit when the tab closes
            try:
                open(os.path.join(TMP, 'window-error.txt'), 'w').write(repr(err))
            except OSError:
                pass
            threading.Thread(target=watchdog, daemon=True).start()
            webbrowser.open(local)
            threading.Event().wait()
