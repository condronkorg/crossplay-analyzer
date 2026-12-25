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
data=Path('apps/probe-data.json').read_text()
ev('''(()=>{const D=%s;window.CrosscheckNative={post(t){const c=JSON.parse(t);let v=null;
 if(c.name==='nyt.status'||c.name==='nyt.signIn')v={connected:true};
 if(c.name==='nyt.get')v={status:D[c.args.path]?200:404,body:D[c.args.path]||''};
 setTimeout(()=>CrosscheckBridge.settle(c.id,true,v),0)}};nytConfigured=true;})()'''%data)
print('load',ev("loadGames({refresh:true}).then(()=>games.length)"))
ev("void openGame('preview01')"); time.sleep(8)
ev("""(()=>{window.E=[];for(const t of ['pointerdown','pointermove','pointerup','pointercancel','lostpointercapture','touchstart','touchmove','touchend','touchcancel','contextmenu','click'])
 document.addEventListener(t,e=>{E.push({t,x:Math.round(e.clientX??e.touches?.[0]?.clientX??-1),y:Math.round(e.clientY??e.touches?.[0]?.clientY??-1),b:e.button,p:e.isPrimary,sx:e.screenX,sy:e.screenY,c:e.cancelable,at:String(e.target.className?.baseVal??e.target.className).slice(0,30),ms:Math.round(performance.now())})},true)})()""")
ev("document.querySelector('.reel-page[data-page=chart]').scrollIntoView()"); time.sleep(2); shot('chart.png')
import re
ui=adb('exec-out','uiautomator','dump','/dev/tty').decode(errors='replace')
m=re.search(r'android\.webkit\.WebView"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]',ui); print('webview',m and m.groups())
ox,oy=(int(m[1]),int(m[2])) if m else (0,int(sys.argv[1]) if len(sys.argv)>1 else 0)
dpr=ev('devicePixelRatio'); print('dpr',dpr,ev('innerWidth+"x"+innerHeight+" "+hardwareConcurrencyNow',) if False else ev('innerWidth+"x"+innerHeight+" "+navigator.userAgent'))
print('touch-action',ev("(()=>{const o=[];for(let n=document.querySelector('.game-chart .mt-area');n;n=n.parentElement)o.push((n.className||n.tagName)+'='+getComputedStyle(n).touchAction);return o.join(' > ')})()"))
box=lambda s: ev("(r=>({x:r.x,y:r.y,w:r.width,h:r.height}))([...document.querySelectorAll(%s)].find(e=>e.offsetWidth).getBoundingClientRect())"%json.dumps(s))
def drag(name,sel,f0,f1,pick,ms=900,fy=.5,dy=0):
    q=box(sel); ev('E.length=0')
    P=lambda fx,yy:(str(round(ox+(q['x']+q['w']*fx)*dpr)),str(round(oy+(q['y']+q['h']*fy+yy)*dpr)))
    ev("(()=>{window.seen=[];clearInterval(window.iv);window.iv=setInterval(()=>{const v=%s;if(seen.at(-1)!==v)seen.push(v)},30)})()"%pick)
    adb('shell','input','swipe',*P(f0,0),*P(f1,dy),str(ms)); time.sleep(1.2)
    e=ev('E'); c=collections.Counter(x['t'] for x in e)
    print('==',name,'picked',ev('seen'),dict(c)); print('   first',[ (x['t'],x['x'],x['y'],x['at'],x['ms']-e[0]['ms']) for x in e[:7]]); print('   last',[(x['t'],x['x'],x['y'],x['ms']-e[0]['ms']) for x in e[-4:]],flush=True)
CP="document.querySelector('.game-chart .chart-pick')?.dataset.turnIndex"
def state(): print('  state',ev("JSON.stringify({tab:CrossplayLayouts.tab,sliding,drag:timelineDrag,engines:quacklePool?.slots.length,queue:quacklePool?.queue.length,cancelled:timelineClickCancelled})"))
state()
for n in (1,2):
    drag('chart right %d'%n,'.game-chart .mt-plot',.1,.9,CP); drag('chart left %d'%n,'.game-chart .mt-plot',.9,.1,CP); state()
drag('chart slow','.game-chart .mt-plot',.1,.9,CP,ms=3000); drag('chart fast','.game-chart .mt-plot',.1,.9,CP,ms=200)
drag('chart drift','.game-chart .mt-plot',.1,.9,CP,dy=40); shot('after.png')
ev("[...document.querySelectorAll('[role=tab]')].find(t=>/Board/.test(t.textContent)).click()"); time.sleep(3); shot('board.png')
drag('slider','.turn-scrubber',.1,.9,'currentTurnIndex'); state()
ev("[...document.querySelectorAll('[role=tab]')].find(t=>/Game/.test(t.textContent)).click()"); time.sleep(3)
drag('chart after slider','.game-chart .mt-plot',.1,.9,CP); state()
