"""TapShare Flow for PC. Run: python tapshare_pc.py   (PC and phone on the same Wi-Fi)"""
import http.client, json, multiprocessing, os, secrets, shutil, socket, sys, tempfile, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote, urlencode

VERSION = 'vDEV'
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
DPORT, KEY, ID, NAME = 8766, secrets.token_hex(4), secrets.token_hex(4), socket.gethostname()
peers, files, remotes, lock = {}, {}, {}, threading.Lock()
last_pc = [time.time()]  # last time this computer's own window/tab polled (used to quit when it is closed)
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
#card{flex:1;min-height:0;background:var(--card);border-radius:28px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:20px;margin-bottom:90px;touch-action:none;cursor:grab;transition:transform 1.4s cubic-bezier(.6,0,.3,1),opacity 1.4s;text-align:center;overflow-wrap:anywhere}
#card img{max-width:100%;max-height:60%;border-radius:16px}#card b{font-size:64px}a{color:var(--pri)}
.fly{transform:translateY(-120vh) scale(.2,1.8);opacity:0}
.fab{position:fixed;right:24px;bottom:24px;width:64px;height:64px;border:0;border-radius:20px;background:var(--pri);color:#fff;font-size:32px;transition:.3s}
.open .fab{border-radius:32px;transform:rotate(45deg)}
menu{position:fixed;right:24px;bottom:96px;margin:0;padding:0;display:none;flex-direction:column;align-items:flex-end;gap:8px}
.open menu{display:flex}menu button{border:0;border-radius:28px;height:52px;padding:0 24px;background:var(--pri);color:#fff;font:600 16px inherit}
dialog{border:0;border-radius:28px;background:var(--card);color:var(--ink);padding:20px;width:min(340px,80vw)}
dialog::backdrop{background:#000b}textarea{box-sizing:border-box;width:100%;border:0;border-radius:16px;padding:12px;background:var(--bg);color:var(--ink);font:inherit;resize:none;margin-bottom:12px}
dialog button{border:0;border-radius:24px;padding:12px 22px;background:var(--pri);color:#fff;font:600 15px inherit}
</style>
<main><h1>TapShare <small style="font-size:14px;color:var(--mute)">%%VER%%</small></h1><p id="status">Looking for other devices…  Phone link: %%URL%%</p>
<div id="peers"></div><div id="card"></div></main>
<div id="ui"><menu><button id="bf">File</button><button id="bt">Text</button></menu><button class="fab" aria-label="Add">+</button></div>
<input type="file" id="pick" hidden>
<dialog id="box"><form method="dialog"><textarea id="msg" rows="5" aria-label="Message" placeholder="Type a message"></textarea><button value="ok">Add</button> <button value="no">Cancel</button></form></dialog>
<script>
const $=s=>document.querySelector(s),card=$('#card'),key=new URLSearchParams(location.search).get('k');
const id=Math.random().toString(36).slice(2),name=/Android|iPhone/.test(navigator.userAgent)?'Phone':'PC';
let item=null,to=null,busy=false,queue=[];
const say=t=>$('#status').textContent=t;
function show(it,got){
  card.replaceChildren();
  const add=(tag,props)=>card.appendChild(Object.assign(document.createElement(tag),props));
  if(!it){add('b',{textContent:'↑'});add('p',{textContent:'Press + to add, then swipe up'});return}
  if(it.type.startsWith('image/'))add('img',{src:it.url,draggable:false});
  if(it.text!=null)add('p',{textContent:it.text});else add('div',{textContent:it.name});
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
let y=null;
card.onpointerdown=e=>{if(!e.target.closest('a,button'))y=e.clientY};
onpointerup=async e=>{
  if(y===null)return;const up=y-e.clientY;y=null;
  if(up<60||!item||busy)return;
  if(!to)return say('Pick a device first');
  busy=true;say('Sending…');
  try{
    const q=new URLSearchParams({k:key,to,name:item.name,type:item.type,text:item.text!=null?1:''});
    const r=await fetch('/send?'+q,{method:'POST',body:item.blob});if(!r.ok)throw await r.text();
    card.classList.add('fly');await new Promise(z=>setTimeout(z,1500));
    item=null;card.style.transition='none';card.classList.remove('fly');show();card.offsetHeight;card.style.transition='';say('Sent ✓')
  }catch(e){say(typeof e==='string'&&e.length<90?e:'Could not send. Try again')}
  busy=false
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
    if(!d.peers.some(p=>p.id===to))to=d.peers.length===1?d.peers[0].id:null;
    $('#peers').replaceChildren(...d.peers.map(p=>{const b=document.createElement('button');b.className='peer'+(p.id===to?' on':'');b.innerHTML='<span>'+(p.kind==='phone'?'📱':'💻')+'</span>';b.append(p.name);b.onclick=()=>to=p.id;return b}));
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
        self.send_response(code)
        for k, v in (('Content-Type', kind), ('Content-Length', str(len(body))), *extra):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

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
                others += [{'id': 'r:' + i, 'name': r['name'], 'kind': r['kind']} for i, r in remotes.items() if now - r['seen'] < 7]
                items, me['items'] = me['items'], []
            return self.reply(json.dumps({'peers': others, 'items': items}).encode(), 'application/json')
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
        with open(os.path.join(TMP, fid), 'wb') as fh:
            left = size
            while left > 0:
                chunk = self.rfile.read(min(1 << 18, left))
                if not chunk: break
                fh.write(chunk); left -= len(chunk)
        return fid

    def drain(self, left):
        while left > 0:
            chunk = self.rfile.read(min(1 << 18, left))
            if not chunk: break
            left -= len(chunk)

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
            resp = c.getresponse(); body = resp.read().decode('utf-8', 'replace'); c.close()
            return None if resp.status == 200 else (body or 'They refused it')
        except (OSError, http.client.HTTPException):
            self.drain(left)  # let the browser finish its upload so it can read our message
            return 'Could not reach that device. Is TapShare open there?'

    def do_POST(self):
        path, q, ok = self.query()
        size = int(self.headers.get('Content-Length', 0))
        if size > 4_000_000_000 or not (path == '/inbox' or (ok and path == '/send')):
            return self.reply(b'No', 'text/plain', 400)
        name, kind, text = q.get('name', 'file'), q.get('type', 'application/octet-stream'), bool(q.get('text'))
        if path == '/inbox':  # another PC or a phone on the LAN sent us something
            with lock:
                now = time.time()
                targets = [i for i, p in peers.items() if now - p['seen'] < 5]
            if not targets:
                return self.reply(b'Open TapShare in a browser on that PC', 'text/plain', 409)
            deliver(targets, name, kind, self.save(size), text)
            return self.reply(b'ok', 'text/plain')
        to = q.get('to', '')
        if to.startswith('r:'):  # forward to another PC or a phone
            r = remotes.get(to[2:])
            if not r:
                self.drain(size)
                return self.reply(b'That device is gone', 'text/plain', 404)
            err = self.relay(r, size, urlencode({'name': name, 'type': kind, 'text': 1 if text else ''}))
            if err:
                return self.reply(err.encode(), 'text/plain', 502)
        elif to in peers:
            deliver([to], name, kind, self.save(size), text)
        else:
            return self.reply(b'No', 'text/plain', 400)
        self.reply(b'ok', 'text/plain')

def deliver(targets, name, kind, fid, text):
    files[fid] = (name, kind, os.path.join(TMP, fid))
    with lock:
        for t in targets:
            peers[t]['items'].append({'id': fid, 'name': name, 'type': kind, 'isText': text})

def beacon(ip):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    msg = json.dumps({'app': 'tapshare', 'id': ID, 'name': NAME, 'port': PORT, 'kind': 'pc'}).encode()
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

def listen():
    mine = local_ips()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('', DPORT))
    while True:
        data, (ip, _) = s.recvfrom(2048)
        if ip in mine: continue  # a beacon from this same computer is never another device
        try:
            m = json.loads(data)
            if m['app'] != 'tapshare' or m['id'] == ID: continue
            with lock: remotes[m['id']] = {'name': m['name'], 'ip': ip, 'port': int(m['port']), 'kind': m.get('kind', 'pc'), 'seen': time.time()}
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
    URL = f'http://{ip}:{PORT}/?k={KEY}'
    class Server(ThreadingHTTPServer):
        allow_reuse_address = os.name != 'nt'
    try:
        server = Server(('0.0.0.0', PORT), H)
    except OSError:  # another copy already has the port: take a free one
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
