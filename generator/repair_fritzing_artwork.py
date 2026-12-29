import sys,json,zipfile,xml.etree.ElementTree as E,copy,shutil,math
from pathlib import Path
from datetime import datetime,timezone
S='http://www.w3.org/2000/svg'; E.register_namespace('',S); E.register_namespace('xlink','http://www.w3.org/1999/xlink')
def tag(t): return '{'+S+'}'+t
def add(p,t,**a): return E.SubElement(p,tag(t),{k.replace('_','-'):str(v) for k,v in a.items()})
def text(p,x,y,s,size=1.7): add(p,'text',x=x,y=y,font_size=size,font_family='sans-serif',fill='#eeeeee').text=s
root=Path(sys.argv[1]); parts=root/'parts'/'arduino-candidates'; previews=root/'previews'/'fritzing-artwork'; backup=root/'rollback'/('contact-presentation-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')); backup.mkdir(parents=True)
for stem,board in [('fcc_arduino_uno_q_4gb','uno-q'),('fcc_arduino_uno_q_2gb','uno-q'),('fcc_arduino_ventuno_q','ventuno-q')]:
 p=parts/(stem+'.fzpz'); shutil.copy2(p,backup/p.name)
try:
 for stem,board in [('fcc_arduino_uno_q_4gb','uno-q'),('fcc_arduino_uno_q_2gb','uno-q'),('fcc_arduino_ventuno_q','ventuno-q')]:
  p=parts/(stem+'.fzpz'); z=zipfile.ZipFile(p); m={n:z.read(n) for n in z.namelist()}; z.close(); f=E.fromstring(m['part.'+stem+'.fzp']); key='svg.breadboard.'+stem+'.svg'; r=E.fromstring(m[key]); g=next(e for e in r.iter() if e.get('id')=='breadboard'); w,h=map(float,r.get('viewBox').split()[2:]); d=json.loads((root/'definitions'/'canonical'/(board+'.json')).read_text(encoding='utf-8-sig')); mp=json.loads((parts/(stem+'.connector-map.json')).read_text(encoding='utf-8-sig')); mp=mp.get('mapping',mp.get('connectors',mp)) if isinstance(mp,dict) else mp
  if isinstance(mp,list): mp={x['physical_identity']:x['fritzing_id'] for x in mp}
  by={mp[c['physical_identity']]:c for c in d['connectors']}; old={e.get('id'):e for e in g if e.get('id')}; groups={}; direct=0
  for c in f.findall('./connectors/connector'):
   q=by[c.get('id')]; ref=q['reference']; pin=c.find('./views/breadboardView/p').get('svgId'); e=old[pin]; g.remove(e); n=int(q['pad_number']) if str(q['pad_number']).isdigit() else 0
   # Image landmark centers measured in the supplied 900px-wide previews.
   xy=None
   if board=='uno-q':
    if ref=='JANALOG1': xy=(43,474+42.6*(n-1)+(42.6 if n>=9 else 0))
    if ref=='JDIGITAL1': xy=(854,1071-42.6*(n-1)-(25.5 if n>=9 else 0))
    if ref=='JCTL1': xy=(769 if n%2 else 726,403-41.8*((n-1)//2))
    if ref=='JSPI1': xy=(514-42.5*((n-1)//2),1062 if n%2 else 1105)
   else:
    if ref=='JANALOG': xy=(17,156+14.3*(n-1)+(14.3 if n>=9 else 0))
    if ref=='JDIGITAL': xy=(286,351-14.3*(n-1)-(8.6 if n>=9 else 0))
   if xy:
    x,y=xy[0]*w/900,xy[1]*h/(1157 if board=='uno-q' else 562); add(g,'circle',id=pin,cx=x,cy=y,r=.65,fill='#ffffff',fill_opacity='.001'); direct+=1
   else: groups.setdefault(ref,[]).append((pin,q))
  # Explicit logical breakout, not physical solder pad positions.
  panelw=43; cols=3; pitch=3.2; x0=w+3; y=3; col=0; maxy=h
  for ref,items in groups.items():
   x=x0+col*panelw; text(g,x,y,ref+' (logical)',2); y+=3
   for pin,q in items:
    if y>max(h,100)-3:
     col+=1; x=x0+col*panelw; y=3; text(g,x,y,ref+' (cont.)',2); y+=3
    add(g,'rect',id=pin,x=x,y=y-1.8,width=2,height=2,rx=.3,fill='#c9a35a',stroke='#222222',stroke_width=.15); text(g,x+3,y,str(q['pad_number'])+' '+str(q.get('display_name') or q.get('net') or '')[:32],1.45); y+=pitch
   y+=3
  width=w+3+(col+1)*panelw; height=max(h,y+2); bg=E.Element(tag('rect'),{'x':str(w+1),'y':'0','width':str(width-w-1),'height':str(height),'fill':'#263238','rx':'1'}); g.insert(0,bg); r.set('width',f'{width}mm'); r.set('height',f'{height}mm'); r.set('viewBox',f'0 0 {width} {height}'); m[key]=E.tostring(r,encoding='utf-8',xml_declaration=True); ids=[e.get('id') for e in r.iter() if e.get('id')]; assert len(ids)==len(set(ids)); assert all(c.find('./views/breadboardView/p').get('svgId') in ids for c in f.findall('./connectors/connector')); tmp=p.with_suffix('.partial');
  with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as out:
   for k,v in m.items(): out.writestr(k,v)
  with zipfile.ZipFile(tmp) as out: assert out.testzip() is None
  tmp.replace(p); (previews/(stem+'-logical-breakout.svg')).write_bytes(m[key]); print(stem, 'direct',direct,'logical',sum(map(len,groups.values())))
except Exception:
 for p in backup.glob('*.fzpz'): shutil.copy2(p,parts/p.name)
 raise
print('Candidate packages updated; runtime and annotation cleanup remain pending. Backup:',backup)
