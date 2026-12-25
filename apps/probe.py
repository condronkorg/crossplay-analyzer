import json, subprocess, sys, time, urllib.request, collections
from pathlib import Path
import websocket
APP='org.crosscheck.app.debug'
def adb(*a): return subprocess.run(['adb',*a],check=True,capture_output=True,timeout=120).stdout
def shot(n): (Path('shots')/n).write_bytes(adb('exec-out','screencap','-p'))
adb('shell','am','start','-W','-n',f'{APP}/org.crosscheck.app.MainActivity'); time.sleep(10)
pid=adb('shell','pidof',APP).decode().strip()
adb('forward','tcp:9222',f'localabstract:webview_devtools_remote_{pid}')
pages=json.load(urllib.request.urlopen('http://127.0.0.1:9222/json')); print(urllib.request.urlopen('http://127.0.0.1:9222/json/version').read().decode())
ws=websocket.create_connection(next(p['webSocketDebuggerUrl'] for p in pages if p['type']=='page'),timeout=120,suppress_origin=True)
def ev(js):
    ws.send(json.dumps({'id':1,'method':'Runtime.evaluate','params':{'expression':js,'awaitPromise':True,'returnByValue':True}}))
    r=json.loads(ws.recv())['result']
    if 'exceptionDetails' in r: raise SystemExit(json.dumps(r)[:1500])
    return r['result'].get('value')
label=sys.argv[1]; data=Path('apps/probe-data.json').read_text()
ev("""(()=>{const D=%s,ids=[];for(let k=1;k<=24;k++)ids.push('preview'+String(k).padStart(2,'0'));const base=i=>'preview0'+((+i.slice(-2)-1)%%4+1);
 localStorage.setItem('crossplay.supabase.session',JSON.stringify({access_token:'s',refresh_token:'s',expires_at:4102444800,user:{id:'u',email:'s@example.com'}}));
 window.P={web:0};window.ERR=[];addEventListener('error',e=>ERR.push(e.message));addEventListener('unhandledrejection',e=>ERR.push('rej '+(e.reason&&e.reason.message)));
 const answer=a=>{P.web++;const r=a.path.replace('/api/crossplay/','').split('?')[0];
  if(r==='status')return{configured:true,auth_required:true,authenticated:true,email:'s@example.com'};if(r==='token')return{configured:true,remembered:true,...D.me};if(r==='me')return D.me;
  if(r==='games'||r==='games/refresh')return{games:ids.map(i=>({...D.games[base(i)],id:i})),refresh:{status:'refreshed'},next_cursor:null};
  const [,g,k]=r.split('/');if(k==='analysis')return{saved:true};
  return{...D.reviews[base(g)],id:g,share_token:'x'.repeat(43),stored_analysis:g!=='preview01'&&+g.slice(-2)%%3&&D.stored[base(g)]||null}};
 window.CrosscheckNative={post(t){const c=JSON.parse(t);let v=null;if(c.name==='nyt.status'||c.name==='nyt.signIn')v={connected:true};
  if(c.name==='web.request'){v={status:200,body:JSON.stringify(answer(c.args))}}setTimeout(()=>CrosscheckBridge.settle(c.id,true,v),60)}};
 nytConfigured=true;})()"""%data)
print('session',ev("Boolean(CrossplayAuth.getSession())"))
print('games',ev("(typeof start==='function'?start():loadGames({refresh:true})).then(()=>games.length)"))
time.sleep(4)
HOOK="""(()=>{window.E=[];if(!window.hooked){hooked=1;for(const t of ['pointerdown','pointermove','pointerup','pointercancel','touchstart','touchmove','touchend','touchcancel','contextmenu','click'])
 document.addEventListener(t,e=>{E.push({t,x:Math.round(e.clientX??e.touches?.[0]?.clientX??-1),y:Math.round(e.clientY??e.touches?.[0]?.clientY??-1),at:String(e.target.className?.baseVal??e.target.className??e.target.nodeName).slice(0,30),p:e.isPrimary,id:e.pointerId,ms:Math.round(performance.now())})},{capture:true,passive:true});
 window.LT=[];new PerformanceObserver(l=>l.getEntries().forEach(e=>LT.push(Math.round(e.duration)))).observe({entryTypes:['longtask']});}})()"""
ev(HOOK)
import re
ui=adb('exec-out','uiautomator','dump','/dev/tty').decode(errors='replace')
m=re.search(r'android\.webkit\.WebView"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]',ui); print('webview',m and m.groups())
ox,oy=(int(m[1]),int(m[2])) if m else (0,136)
dpr=ev('devicePixelRatio'); print('dpr',dpr,ev('innerWidth+"x"+innerHeight+" "+hardwareConcurrencyNow',) if False else ev('innerWidth+"x"+innerHeight+" "+navigator.userAgent'))
print('touch-action',ev("(()=>{const o=[];for(let n=document.querySelector('.game-chart .mt-area');n;n=n.parentElement)o.push((n.className||n.tagName)+'='+getComputedStyle(n).touchAction);return o.join(' > ')})()"))
box=lambda s: ev("(r=>({x:r.x,y:r.y,w:r.width,h:r.height}))([...document.querySelectorAll(%s)].find(e=>e.offsetWidth).getBoundingClientRect())"%json.dumps(s))
PICK={'chart':"document.querySelector('.game-chart .chart-pick')?.dataset.turnIndex",'slider':'currentTurnIndex'}
def drag(name,sel,f0,f1,kind,ms=900,fy=.5,hold=0):
    q=box(sel); ev('E.length=0;LT.length=0')
    P=lambda fx:(str(round(ox+(q['x']+q['w']*fx)*dpr)),str(round(oy+(q['y']+q['h']*fy)*dpr)))
    ev("(()=>{window.seen=[];clearInterval(window.iv);window.iv=setInterval(()=>{const v=%s;if(seen.at(-1)!==v)seen.push(v)},16)})()"%PICK[kind])
    if hold:
        n=8; pts=[P(f0+(f1-f0)*k/n) for k in range(n+1)]
        adb('shell','; '.join(['input motionevent DOWN %s %s'%pts[0],'sleep %s'%hold]+['input motionevent MOVE %s %s'%x for x in pts[1:]]+['input motionevent UP %s %s'%pts[-1]]))
    else: adb('shell','input','swipe',*P(f0),*P(f1),str(ms))
    time.sleep(1.2); e=ev('E'); c=collections.Counter(x['t'] for x in e)
    can=[x['ms']-e[0]['ms'] for x in e if 'cancel' in x['t']]
    print('==',label,name,'picked',ev('seen'),dict(c),'cancel at',can,'last move',max([x['ms']-e[0]['ms'] for x in e if x['t']=='pointermove'] or [0]),'up',[x['ms']-e[0]['ms'] for x in e if x['t']=='pointerup'],'primary',sorted({(x.get('p'),x.get('id')) for x in e if x['t'].startswith('pointer')},key=str),'longtasks',ev('[LT.length,Math.max(0,...LT)]'),flush=True)
def tap(sel):
    q=box(sel); adb('shell','input','tap',str(round(ox+(q['x']+q['w']/2)*dpr)),str(round(oy+(q['y']+q['h']/2)*dpr)))
shot(label+'-games.png'); print('card',box('.game-card')); tap('.game-card'); time.sleep(6); print('open',ev("document.body.className"),'change',ev("document.documentElement.dataset.screenChange||''"),'err',ev('ERR'))
C='.game-chart .mt-plot'; G="input swipe"
def sh(*c): adb('shell','; '.join(c))
def page(k):
    ev("[...document.querySelectorAll('[role=tab]')].find(t=>/%s/.test(t.textContent))?.click()"%('Game' if k=='chart' else 'Board')); time.sleep(1.5)
    if k=='chart': ev("document.querySelector('.reel-page[data-page=chart]').scrollIntoView()"); time.sleep(.8)
def check(why):
    if not ev("document.body.classList.contains('game-open')"): ev("void openGame('preview01')"); time.sleep(4)
    page('chart'); drag(why+' > chart',C,.1,.9,'chart'); drag(why+' > chart back',C,.9,.1,'chart',ms=1500)
    page('board'); drag(why+' > slider','.turn-scrubber',.1,.9,'slider',ms=1500); drag(why+' > slider back','.turn-scrubber',.9,.1,'slider')
check('fresh'); page('chart'); shot(label+'-chart.png')
drag('hold chart',C,.1,.9,'chart',hold=.8); drag('hold chart back',C,.9,.1,'chart',hold=.8)
def front(): adb('shell','am','start','-W','-n',f'{APP}/org.crosscheck.app.MainActivity'); time.sleep(2)
def attempt(n,f):
    try: f(); check(n)
    except Exception as e: print('!!',n,repr(e)[:300],flush=True)
def cdp(m,**k):
    ws.send(json.dumps({'id':1,'method':m,'params':k})); return json.loads(ws.recv())
def rest(kind,sel):
    q=box(sel); R={'x':200,'y':90,'id':1}; F=lambda f:{'x':q['x']+q['w']*f,'y':q['y']+q['h']/2,'id':2}
    t=lambda k,*p:cdp('Input.dispatchTouchEvent',type=k,touchPoints=list(p)); out=[]
    t('touchStart',R); t('touchStart',R,F(.1))
    for k in range(1,9): t('touchMove',R,F(.1+k/10)); time.sleep(.15); out.append(ev(PICK[kind]))
    t('touchEnd',R); t('touchEnd'); time.sleep(.5); print('== thumb resting',kind,out,flush=True)
page('chart'); rest('chart',C); page('board'); rest('slider','.turn-scrubber')
b4=ev('CrossplayLayouts.tab'); page('chart'); at="[...document.querySelectorAll('.reel-page')].findIndex(p=>Math.abs(p.getBoundingClientRect().left)<5&&Math.abs(p.getBoundingClientRect().top-document.querySelector('.reel-page').parentElement.getBoundingClientRect().top)<20&&p.offsetWidth)"
q=box(C); X=str(round(ox+(q['x']+q['w']/2)*dpr)); Y=oy+(q['y']+q['h']/2)*dpr; n0=ev(at); adb('shell','input','swipe',X,str(round(Y)),X,str(round(Y-700)),'250'); time.sleep(1.5); print('== vertical swipe on chart, page',n0,'->',ev(at),flush=True)
attempt('home while touching',lambda:(sh('input motionevent DOWN 540 1200','input motionevent MOVE 540 1220','input keyevent HOME','sleep 1','input motionevent UP 540 1220'),time.sleep(1),front()))
attempt('busy page',lambda:(page('board'),ev("setTimeout(()=>{const t=performance.now();while(performance.now()-t<3500);},300);1"),sh('input swipe 200 1600 900 1600 900','input swipe 900 1600 200 1600 500'),time.sleep(4)))
attempt('reload game',lambda:(ev("closeGame()"),time.sleep(1.5),tap('.game-card'),time.sleep(5)))
print('state',ev("JSON.stringify({tab:CrossplayLayouts.tab,err:[...new Set(ERR)]})"))
