#requires -Version 7.0
[CmdletBinding()]
param(
    [string]$Root = 'D:\Engineering\Fritzing-Parts',
    [switch]$PreviewOnly,
    [switch]$NoLaunch
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$Python = Join-Path $Root 'environments\pdf312\Scripts\python.exe'
$Fritzing = Join-Path $HOME 'EngineeringTools\Fritzing\Fritzing-1.0.8-x64\Fritzing.exe'
$Ngspice = 'C:\Program Files\KiCad\11.0\bin\ngspice.dll'
$AppData = Join-Path $env:APPDATA 'Fritzing'
$Inkscape = @(
    'C:\Program Files\Inkscape\bin\inkscape.com'
    'C:\Program Files\Inkscape\bin\inkscape.exe'
    'C:\Program Files\Inkscape\inkscape.com'
    'C:\Program Files\Inkscape\inkscape.exe'
) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $Inkscape) {
    $Found = Get-Command inkscape.com, inkscape.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Found) { $Inkscape = $Found.Source }
}
if (-not $Inkscape) { throw 'Inkscape CLI was not found. No packages modified.' }
foreach ($Required in @($Python, $Ngspice, $Fritzing, (Join-Path $Root 'parts\arduino-candidates'))) {
    if (-not (Test-Path -LiteralPath $Required)) { throw "Required local resource missing: $Required" }
}
if (-not $PreviewOnly -and (Get-Process -Name Fritzing -ErrorAction SilentlyContinue)) {
    throw 'Save your sketches and close Fritzing before running this script. No packages modified.'
}
$Code = @'
"""FCC Arduino native-vector rebuild. Run through Repair-FCC-Arduino.ps1."""
import argparse, collections, copy, csv, ctypes as C, hashlib, json, math, os, re, shutil, subprocess, sys, tempfile, zipfile
import xml.etree.ElementTree as E
from datetime import datetime, timezone
from pathlib import Path

S = 'http://www.w3.org/2000/svg'
E.register_namespace('', S)
VIEWS = ('breadboard','schematic','pcb','icon')
CONFIGS = [
 ('fcc_arduino_uno_q_4gb','uno-q','fcc.arduino.uno_q.4gb.v1',196,'4 GB'),
 ('fcc_arduino_uno_q_2gb','uno-q','fcc.arduino.uno_q.2gb.v1',196,'2 GB'),
 ('fcc_arduino_ventuno_q','ventuno-q','fcc.arduino.ventuno_q.v1',539,None)]
# Source SHA and reviewed vector-only drawing range. These are deliberately
# bound to the exact original SVGs, not arbitrary document layer offsets.
ART = {
 'uno-q': ('b382e2ca67c3ce31c62c6503768c7b5de16315ee8a0a87d9b8d0cf5b1da58e53',16,1483,
           (2.08579,5.14209,313.123,402.469),(2.08579,1.90918,313.123,405.702),53.34,68.58),
 'ventuno-q': ('01394e8ab1e2ce098571b8708364e06375151423344409a679d37eb17762472d',15,8122,
           (4.47129,1.90576,925.029,578.262),(2.5083,1.90576,927,594),160,100)}
MPN = {'CL03A104KP3NNNC':1e-7,'C0805C476M9PAC7800':47e-6,
       'GRM31CR61A107MEA8L':100e-6,'C1005A475M6R3NT':4.7e-6,
       'GRM21BR61H106ME43L':10e-6,'GRM033R60J105MEA2D':1e-6,
       '0603B103K500CT':10e-9,'CL05B391KB5NNNC':390e-12,
       'CL10B102KB8WPNC':1e-9,'RC0201FR-0710KL':10000,
       'RC0201FR-074K7L':4700,'RC0201FR-07100KL':100000,
       'AC0201FR-07220KL':220000,'RC0201FR-071KL':1000,
       'CRCW0402100KFKEDC':100000,'RC0201FR-0724KL':24000,
       'RC0402FR-072ML':2000000}
# Nominal values decoded from part numbers, not vendor behavioral models.
# Exact matches and local CAD two-node connectivity only.
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,d): p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def fmt(x): return f'{float(x):.6f}'.rstrip('0').rstrip('.') or '0'
def a(p,t,**kw): return E.SubElement(p,'{'+S+'}'+t,{k.replace('_','-'):fmt(v) if isinstance(v,(int,float)) else str(v) for k,v in kw.items()})
def label(p,x,y,t,size=1.6,fill='#252525',**kw):
    a(p,'text',x=x,y=y,font_family='Droid Sans',font_size=size,fill=fill,**kw).text=t
def svg(w,h):
    return E.Element('{'+S+'}svg',{'width':fmt(w)+'mm','height':fmt(h)+'mm','viewBox':f'0 0 {fmt(w)} {fmt(h)}','version':'1.1'})
def xml(e): return E.tostring(e,encoding='utf-8',xml_declaration=True)
def child(p,t,text=None,**kw):
    e=E.SubElement(p,t,{k:str(v) for k,v in kw.items()});e.text=text;return e
def settext(p,t,value):
    e=p.find(t)
    if e is None:e=child(p,t)
    e.text=str(value)
def prop(f,key,val):
    p=f.find('properties')
    if p is None:p=child(f,'properties')
    e=next((q for q in p if q.get('name')==key),None)
    if e is None:e=child(p,'property',name=key)
    e.text=str(val)
def pt(b,c):
    x,y=map(float,c['board_xy_candidate'])
    return (x,y+68.58) if b=='uno-q' else (185.0036-y,x-98.501095)
def pin_name(c): return str(c.get('display_name') or c.get('net') or c['physical_identity'])
def contact_layers(c): return ('copper1','copper0') if c.get('drill') else (('copper0',) if c['layer']=='B.Cu' else ('copper1',))
def read_art(root,b):
    expected,lo,hi,board,extent,w,h=ART[b]
    p=root/'previews'/'manufacturer-artwork'/f'{b}-reference.svg'
    if sha(p)!=expected: raise ValueError(f'Unreviewed source SVG: {p}; expected SHA256 {expected}')
    r=E.parse(p).getroot()
    nodes=list(r[1][0])[lo:hi]
    assert nodes[0].tag=='{'+S+'}path'
    # The single VENTUNO clipped group in this range contains pinout
    # document graphics. No external resources, clip, mask, filter, use.
    paths=[copy.deepcopy(n) for n in nodes if n.tag=='{'+S+'}path']
    for n in paths:
        n.attrib.pop('id',None)
        assert not any(k in n.attrib for k in ('clip-path','mask','filter'))
    bx,by,bw,bh=board; ex,ey,ew,eh=extent
    sx,sy=w/bw,h/bh
    assert abs(sx/sy-1)<.003
    # Actual body has known dimensions; a small margin accommodates connector overhang.
    left=max(0,(bx-ex)*sx);top=max(0,(by-ey)*sy)
    right=max(0,(ex+ew-bx-bw)*sx);bottom=max(0,(ey+eh-by-bh)*sy)
    return paths,(sx,sy,-bx*sx,-by*sy),(left,top,right,bottom)
def transform(group,mat,x=0,y=0):
    sx,sy,tx,ty=mat
    return a(group,'g',transform=f'matrix({fmt(sx)} 0 0 {fmt(sy)} {fmt(tx+x)} {fmt(ty+y)})')
def outline(group,paths,mat,x,y,mirror=False,w=0,**attrs):
    if mirror:
        gg=a(group,'g',transform=f'translate({fmt(x+w)} {fmt(y)}) scale(-1 1)')
        gg=transform(gg,mat)
    else:gg=transform(group,mat,x,y)
    p=copy.deepcopy(paths[0]);p.attrib.update(attrs);gg.append(p)
def draw_pad(g,c,x,y,id,colour,solid=True):
    # CAD pad centroid; solder-land representation, not cable mating geometry.
    sz=c.get('pad_size') or ['0.5','0.5']; u,v=map(float,sz[:2]);u=max(.12,u);v=max(.12,v)
    if c.get('drill'):
        r=min(u,v)/2
        d=min(float(v) for v in c['drill'] if re.fullmatch(r'[0-9.]+',str(v)))/2
        if d>=r:r=d+.10
        a(g,'circle',id=id,cx=x,cy=y,r=(r+d)/2,fill='none',stroke=colour,stroke_width=r-d)
    else:
        # Use an equal-area circular target to avoid asserting unverified pad rotation.
        # The name and centroid are exact; PCB is documentation only.
        a(g,'circle',id=id,cx=x,cy=y,r=max(.06,min(u,v)/2),fill=colour,stroke='none')
def artwork(root,b,contacts,ram):
    paths,mat,margins=read_art(root,b);_,_,_,_,_,w,h=ART[b];l,t,r,bot=margins
    # Put ONLY the rear connector lands in compact labeled strips, not a
    # second empty board. Preserve pin-to-pin pitch within each connector,
    # mirror its contacts, and rotate long vertical strips to fit below the top.
    tw=w+l+r;th=h+t+bot
    topx=l;topy=t+2.8
    rear_groups=collections.defaultdict(list)
    for c in contacts:
        if c['layer']=='B.Cu':rear_groups[c['reference']].append(c)
    strips=[];sx=0;sy=0;rowh=0
    for ref,items in rear_groups.items():
        coords=[(w-pt(b,c)[0],pt(b,c)[1]) for c in items]
        if max(y for x,y in coords)-min(y for x,y in coords)>max(x for x,y in coords)-min(x for x,y in coords):
            coords=[(y,-x) for x,y in coords] # rigid rotation, pitch unchanged
        minx=min(x for x,y in coords);miny=min(y for x,y in coords)
        pts=[(x-minx+1,y-miny+1) for x,y in coords]
        sw=max(x for x,y in pts)+1;sh=max(y for x,y in pts)+1
        if sx and sx+sw>tw:sx=0;sy+=rowh+2;rowh=0
        strips.append((ref,items,pts,sx,sy,sw,sh))
        sx+=sw+2;rowh=max(rowh,sh+2.2)
    rear_y=th+2.8+4.0
    W=tw;H=rear_y+sy+rowh if strips else th+2.8
    bb=svg(W,H);g=a(bb,'g',id='breadboard')
    a(bb,'desc').text='Arduino manufacturer pinout vector art, modified by FCC Engineering, CC BY-SA 4.0. Rear contacts grouped below the board; connector-local pitch retained, but their placement is not a back-side board map.'
    label(g,topx+1,2.0,'TOP',1.6,'#6c6c6c')
    front=transform(g,mat,topx,topy)
    for n in paths:front.append(copy.deepcopy(n))
    if strips:label(g,1,rear_y-1.1,'REAR CONTACTS (grouped; not board positions)',1.55,'#626262')
    for ref,items,pts,xx,yy,sw,sh in strips:
        yy+=rear_y;label(g,xx+0.3,yy+1.4,ref,1.45,'#565656')
        a(g,'rect',x=xx,y=yy+2.2,width=sw,height=sh,rx=.35,fill='#343434',stroke='#232323',stroke_width=.12)
        for c,(x,y) in zip(items,pts):
            sz=c.get('pad_size') or ['.5','.5'];radius=max(.085,min(.32,min(map(float,sz))/2))
            a(g,'circle',id=c['fid']+'pin',cx=xx+x,cy=yy+2.2+y,r=radius,fill='#d8b15b',stroke='#49391e',stroke_width=.045)
    for c in contacts:
        if c['layer']=='B.Cu':continue
        x,y=pt(b,c)
        fid=c['fid'];sz=c.get('pad_size') or ['.5','.5']
        radius=max(.085,min(.63,min(map(float,sz))/2))
        a(g,'circle',id=fid+'pin',cx=topx+x,cy=topy+y,r=radius,fill='#d8b15b',fill_opacity=.42,stroke='#49391e',stroke_width=.045)
    # Single tightly cropped top-board icon, no contact map or margins from rear.
    ico=svg(tw,th);ig=a(ico,'g',id='icon');fg=transform(ig,mat,l,t)
    for n in paths:fg.append(copy.deepcopy(n))
    if ram:label(ig,l+w*.786,t+h*.51,ram,2.1,'#e3e3e3',text_anchor='middle')
    return bb,ico,(w,h)
def schematic(contacts,title,b):
    # Grid-aligned two-sided blocks, grouped by physical connector.
    groups=collections.defaultdict(list)
    for c in contacts:groups[c['reference']].append(c)
    blocks=[]
    for ref,items in groups.items():
        for i in range(0,len(items),32):
            block=items[i:i+32];n=(len(block)+1)//2
            blocks.append((ref+(f' ({i+1}-{i+len(block)})' if len(items)>32 else ''),block,n))
    columns=3 if b=='uno-q' else 5
    bins=[[] for _ in range(columns)];heights=[0]*columns
    for item in sorted(blocks,key=lambda x:-x[2]):
        idx=min(range(columns),key=lambda k:heights[k]);bins[idx].append(item);heights[idx]+=item[2]+3
    grid=2.54; pitch=grid; lead=grid*2; fs=1.65
    def txt(c):return str(c['pad_number'])+' '+pin_name(c)
    widths=[]
    for blocks in bins:
        longest=max((len(txt(c)) for _,cs,_ in blocks for c in cs),default=10)
        widths.append(math.ceil((2*(longest*.96+4)+2*lead)/grid)*grid)
    width=sum(widths)+grid*(columns-1)+.4; height=(max(heights)+3)*grid
    r=svg(width,height);g=a(r,'g',id='schematic')
    label(g,1,3,title,2.4,font_weight='bold')
    x=.2
    for cw,blocks in zip(widths,bins):
        y=2*grid
        for ref,cs,n in blocks:
            left=x+lead;right=x+cw-lead;bottom=y+(n+1)*grid
            a(g,'rect',x=left,y=y,width=right-left,height=bottom-y,fill='#f9f9f9',stroke='#333333',stroke_width=.24)
            label(g,(left+right)/2,y+1.85,ref,1.75,'#087f83',text_anchor='middle',font_weight='bold')
            for j,c in enumerate(cs):
                side=j//n;yy=y+(j%n+1)*grid+.5*grid
                outer=x if side==0 else x+cw
                inner=left if side==0 else right
                fid=c['fid']
                a(g,'line',id=fid+'pin',x1=outer,y1=yy,x2=inner,y2=yy,stroke='#505050',stroke_width=.24)
                a(g,'rect',id=fid+'terminal',x=outer-.1,y=yy-.1,width=.2,height=.2,fill='none',stroke='none')
                label(g,inner+(1 if side==0 else -1),yy+.55,txt(c),fs,text_anchor='start' if side==0 else 'end')
            y=bottom+2*grid
        x+=cw+grid
    return r
def pcb(root,b,contacts):
    paths,mat,_=read_art(root,b);_,_,_,_,_,w,h=ART[b]
    r=svg(w,h);silk=a(r,'g',id='silkscreen')
    outline(silk,paths,mat,0,0,fill='none',stroke='#ffffff',**{'stroke-width':'0.75'})
    label(silk,w/2,h/2,'DOCUMENTATION ONLY',2.1,'#ffffff',text_anchor='middle')
    layers={k:a(r,'g',id=k) for k in ('copper0','copper1')}
    for c in contacts:
        x,y=pt(b,c)
        for k in contact_layers(c): draw_pad(layers[k],c,x,y,c['fid']+'pad'+('_bottom' if k=='copper0' else ''),'#f7bd13')
    return r
def nominal_uno(ref,evs):
    # Manufacturer PDF text has ref and nominal value aligned in adjacent lines.
    # Reject ambiguity and unrelated columns. No inference from generic package size.
    result=collections.defaultdict(list)
    for ev in evs:
        if ref not in ev['references']:continue
        for i,line in enumerate(ev['context'][:-1]):
            for m in re.finditer(r'(?<!\w)'+re.escape(ref)+r'(?!\w)',line):
                pat=r'\b(\d+(?:\.\d+)?)(PF|NF|UF)(?=/)' if ref.startswith('C') else r'\b(\d+(?:\.\d+)?)(K|M|R)(?=_|\s|$)'
                for v in re.finditer(pat,ev['context'][i+1]):
                    if abs(v.start()-m.start())<=3:
                        value=float(v[1])*{'PF':1e-12,'NF':1e-9,'UF':1e-6,'K':1e3,'M':1e6,'R':1}[v[2]]
                        result[value].append(f"{ev['file']}:{ev['line']}")
    if len(result)==1:
        val,src=next(iter(result.items()))
        return val,sorted(set(src))
    return None,[]
def model(root,b,stem,d,contacts):
    inv=load(root/'definitions'/'extracted'/f'{b}-electrical-candidates.json')
    netmap=collections.defaultdict(list)
    for c in contacts:
        if c.get('net') and not c['net'].startswith('Net'):netmap[c['net']].append(c['fid'])
    rows=[];skips=[]
    for p in inv['passive_inventory']:
        ref=p['reference'];pads=p['pads'];nets=sorted({q['net'] for q in pads})
        if not ref.startswith(('R','C')) or len(pads)!=2 or len(nets)!=2 or not set(nets)<=set(netmap):continue
        if b=='uno-q':value,evidence=nominal_uno(ref,inv['manufacturer_reference_evidence'])
        else:value=MPN.get(p['value']);evidence=[p['value']] if value is not None else []
        if value is None or not value>0:skips.append(ref);continue
        rows.append(dict(ref=ref,kind=ref[0],nets=nets,value_si=value,evidence=evidence))
    assert rows,stem
    # Avoid mixing unnamed / ambiguous nets. CAD-direct named nets only.
    ports=sorted({n for row in rows for n in row['nets']}); nodes={n:'N'+str(i+1) for i,n in enumerate(ports)}
    name='FCC_'+stem.upper()+'_PASSIVE'
    lines=['.SUBCKT '+name+' '+' '.join(nodes[n] for n in ports)]
    for i,row in enumerate(rows):
        n1,n2=row['nets'];lines.append(f"{row['kind']}{i+1} {nodes[n1]} {nodes[n2]} {row['value_si']:.12g}")
    lines.append('.ENDS '+name)
    line='X{instanceTitle} '+' '.join('{net '+netmap[n][0]+'}' for n in ports)+' '+name
    return dict(name=name,model='\n'.join(lines),line=line,ports=ports,rows=rows,excluded_unresolved=skips)
def make_fzp(f,b,ram,d,contacts,sp):
    for key in ('buses','spice'):
        for old in f.findall(key):f.remove(old)
    title=f.findtext('title');settext(f,'description',
      'Manufacturer vector illustration, adapted by FCC Engineering (CC BY-SA 4.0). Top solder-contact reference and compact grouped rear contacts (not rear board positions). CAD net names and nominal passive SPICE model only; no regulator, processor, digital protocol, USB, or active electronics simulation. External test sources required. PCB documentation only, not a mating footprint. Native Fritzing validation pending.')
    for k,v in d['metadata'].items():prop(f,k.replace('_',' '),v)
    for k,v in {'manufacturer':'Arduino','artwork':'Manufacturer vector; compact grouped rear contacts','artwork license':'CC BY-SA 4.0 (Arduino, adapted); https://creativecommons.org/licenses/by-sa/4.0/','contacts':len(contacts),'simulation':'Nominal direct external-net R/C only; no active functions','simulation scope':f"{len(sp['rows'])} modeled passives; {len(sp['excluded_unresolved'])} unresolved direct passives omitted",'fabrication':'Documentation only; not qualified','qualification':'Structural candidate; runtime pending','source CAD reference':d['source_mpn']}.items():prop(f,k,v)
    if b=='uno-q':
        # Official combined UNO Q datasheet (ABX00162/ABX00173).
        sku='ABX00173' if ram=='4 GB' else 'ABX00162'
        spec={'part number':sku,'RAM':ram,'RAM type':'LPDDR4X','eMMC':'32 GB' if ram=='4 GB' else '16 GB',
              'MCU':'STM32U585','wireless':'Wi-Fi 5 / Bluetooth 5.1',
              'datasheet':'https://docs.arduino.cc/resources/datasheets/ABX00162-ABX00173-datasheet.pdf'}
    else:
        spec={'part number':'ABX00181','RAM':'16 GB','RAM type':'LPDDR5','eMMC':'64 GB',
              'MCU':'STM32H5F5','processor':'Qualcomm Dragonwing QCS8275',
              'wireless':'Wi-Fi 6 / Bluetooth 5.3','manufacturer documentation':'https://docs.arduino.cc/hardware/ventuno-q'}
    for k,v in spec.items():prop(f,k,v)
    prop(f,'board dimensions','53.34 x 68.58 mm' if b=='uno-q' else '160 x 100 mm')
    prop(f,'physical contact scope','CAD solder land centroids; rear groups relocated for access')
    prop(f,'artwork original',d['manufacturer_artwork']['source'].replace('\\','/').rsplit('/',1)[-1])
    vp=f.find('./views/pcbView/layers')
    for e in list(vp):vp.remove(e)
    for k in ('copper0','copper1','silkscreen'):child(vp,'layer',layerId=k)
    by={c['fid']:c for c in contacts}; netmap=collections.defaultdict(list)
    for e in f.findall('./connectors/connector'):
        c=by[e.get('id')]; e.set('name',pin_name(c))
        if c['reference'] in ('JANALOG','JANALOG1','JDIGITAL','JDIGITAL1'):e.set('type','female')
        settext(e,'description',f"{c['physical_identity']}; CAD net: {c.get('net') or 'unassigned'}; {c.get('interface','')}; {c.get('voltage_domain') or 'voltage domain unverified'}; {c['layer']} solder-contact centroid")
        for view in ('breadboard','schematic','pcb'):
            vv=e.find(f'./views/{view}View')
            for p in list(vv):vv.remove(p)
            if view=='breadboard':child(vv,'p',layer=view,svgId=c['fid']+'pin')
            elif view=='schematic':child(vv,'p',layer=view,svgId=c['fid']+'pin',terminalId=c['fid']+'terminal')
            else:
                for k in contact_layers(c):child(vv,'p',layer=k,svgId=c['fid']+'pad'+('_bottom' if k=='copper0' else ''))
        if c.get('net'):netmap[c['net']].append(c['fid'])
    # Retain same-net buses from canonical CAD, except anonymous named auto-nets.
    buses=child(f,'buses')
    for i,(net,ids) in enumerate(sorted(netmap.items())):
        if len(ids)>1 and not net.startswith('Net'):
            bus=child(buses,'bus',id='bus'+str(i))
            for fid in ids:child(bus,'nodeMember',connectorId=fid)
    spice=child(f,'spice');child(spice,'line',sp['line']);child(spice,'model',sp['model'])
    return f
def verify_identity(f,contacts):
    expected={c['fid']:c['physical_identity'] for c in contacts}
    return all((e.findtext('description') or '').split(';')[0].strip()==expected.get(e.get('id')) for e in f.findall('./connectors/connector'))
def validate(f,views,n):
    cs=f.findall('./connectors/connector');assert len(cs)==n and len({c.get('id') for c in cs})==n
    for view,r in views.items():
        assert all(e.tag.split('}')[-1] in ('svg','desc','g','path','circle','rect','line','text') for e in r.iter())
        ids=[e.get('id') for e in r.iter() if e.get('id')]
        assert len(ids)==len(set(ids)),view
        for c in cs:
            for p in c.findall(f'./views/{view}View/p'):
                for k in ('svgId','terminalId'):
                    if p.get(k):assert p.get(k) in ids,(view,c.get('id'),p.get(k))
    assert f.find('spice/line') is not None
    assert 'VRAIL' not in f.findtext('spice/model')
def render(ink,source,dest):
    subprocess.run([str(ink),str(source),'--export-area-page','--export-width=1500','--export-filename='+str(dest)],check=True,capture_output=True)
    assert dest.stat().st_size>1000,dest
def qualify_ngspice(dll,sp):
    # AC current through every source must match the analytic nominal R/C network.
    messages=[]
    with os.add_dll_directory(str(dll.parent)) if hasattr(os,'add_dll_directory') else __import__('contextlib').nullcontext():
        lib=C.CDLL(str(dll))
    txt=C.CFUNCTYPE(C.c_int,C.c_char_p,C.c_int,C.c_void_p)
    ex=C.CFUNCTYPE(C.c_int,C.c_int,C.c_bool,C.c_bool,C.c_int,C.c_void_p)
    @txt
    def log(msg,ident,user):
        if msg:messages.append(msg.decode(errors='replace'))
        return 0
    @ex
    def leave(*args):return 0
    lib.ngSpice_Init.argtypes=[txt,txt,ex,C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p];lib.ngSpice_Init.restype=C.c_int
    lib.ngSpice_Circ.argtypes=[C.POINTER(C.c_char_p)];lib.ngSpice_Circ.restype=C.c_int
    lib.ngSpice_Command.argtypes=[C.c_char_p];lib.ngSpice_Command.restype=C.c_int
    class Complex(C.Structure):_fields_=[('real',C.c_double),('imag',C.c_double)]
    class Vec(C.Structure):_fields_=[('name',C.c_char_p),('typ',C.c_int),('flags',C.c_short),('real',C.POINTER(C.c_double)),('comp',C.POINTER(Complex)),('length',C.c_int)]
    lib.ngGet_Vec_Info.argtypes=[C.c_char_p];lib.ngGet_Vec_Info.restype=C.POINTER(Vec)
    assert lib.ngSpice_Init(log,log,leave,None,None,None,None)==0
    ports=sp['ports'];amplitudes={n:(i+1)/(len(ports)+1) for i,n in enumerate(ports)}
    names={n:'p'+str(i+1) for i,n in enumerate(ports)}
    lines=['FCC nominal passive AC qualification']+sp['model'].splitlines()
    lines+=['Xtest '+' '.join(names[n] for n in ports)+' '+sp['name']]
    lines += [f"V{i+1} {names[n]} 0 DC 0 AC {amplitudes[n]:.14g}" for i,n in enumerate(ports)]
    lines += ['.ac lin 1 1000 1000','.end']
    raw=[l.encode() for l in lines];arr=(C.c_char_p*(len(raw)+1))(*raw,None)
    assert lib.ngSpice_Circ(arr)==0
    assert lib.ngSpice_Command(b'run')==0
    expected={n:0j for n in ports}
    for row in sp['rows']:
        n,m=row['nets'];y=1/row['value_si'] if row['kind']=='R' else 2j*math.pi*1000*row['value_si']
        current=y*(amplitudes[n]-amplitudes[m]);expected[n]-=current;expected[m]+=current
    errors=[]
    for i,n in enumerate(ports):
        q=lib.ngGet_Vec_Info(f'v{i+1}#branch'.encode())
        if not q:raise RuntimeError(f'Missing AC vector {n}: {messages[-12:]}')
        v=q.contents
        assert v.comp and v.length>=1
        actual=complex(v.comp[0].real,v.comp[0].imag);err=abs(actual-expected[n])
        assert err<=1e-9+1e-5*abs(expected[n]),(n,actual,expected[n])
        errors.append(err)
    return {'passed':True,'frequency_hz':1000,'ports':len(ports),'max_current_error_a':max(errors),'netlist':'\n'.join(lines)+'\n'}
def atomic(source,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    temp=target.with_name(target.name+'.fcc-partial')
    try:shutil.copy2(source,temp);os.replace(temp,target)
    finally:temp.unlink(missing_ok=True)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('root',type=Path);ap.add_argument('--inkscape',type=Path,required=True);ap.add_argument('--ngspice',type=Path);ap.add_argument('--appdata',type=Path);ap.add_argument('--test-only',action='store_true');args=ap.parse_args()
    root=args.root;parts=root/'parts';cand=parts/'arduino-candidates';stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    stage=root/'validation'/('arduino-v3-'+stamp);stage.mkdir(parents=True)
    jobs=[];receipt=[]
    for stem,b,module,n,ram in CONFIGS:
        d=load(root/'definitions'/'canonical'/f'{b}.json')
        assert d['geometry_revision']>=2 and d['pinout_revision']>=3
        mp=load(cand/(stem+'.connector-map.json'));assert len(mp)==n and len(set(mp.values()))==n
        assert set(mp)=={c['physical_identity'] for c in d['connectors']}
        contacts=sorted((dict(c,fid=mp[c['physical_identity']]) for c in d['connectors']),key=lambda c:int(c['fid'][9:]))
        _,_,_,_,_,w,h=ART[b]
        assert all(-.1<=pt(b,c)[0]<=w+.1 and -.1<=pt(b,c)[1]<=h+.1 for c in contacts)
        with zipfile.ZipFile(cand/(stem+'.fzpz')) as z:
            f=E.fromstring(z.read('part.'+stem+'.fzp'))
        assert f.get('moduleId')==module and {c.get('id') for c in f.findall('./connectors/connector')}==set(mp.values())
        assert verify_identity(f,contacts),f'Physical connector identity mismatch: {stem}'
        settext(f,'title','Arduino UNO Q '+ram.replace(' ','') if b=='uno-q' else 'Arduino VENTUNO Q')
        bb,icon,body=artwork(root,b,contacts,ram);views={'breadboard':bb,'icon':icon,'schematic':schematic(contacts,f.findtext('title'),b),'pcb':pcb(root,b,contacts)}
        sp=model(root,b,stem,d,contacts);f=make_fzp(f,b,ram,d,contacts,sp)
        validate(f,views,n)
        (stage/(stem+'.lib')).write_text(sp['model']+'\n',encoding='utf-8')
        dump(stage/(stem+'-model-evidence.json'),sp)
        # Only local Windows installation may qualify its ngspice engine.
        sim=qualify_ngspice(args.ngspice,sp) if args.ngspice else {'passed':False,'reason':'Simulator not supplied (test-only)'}
        if sim.get('netlist'):(stage/(stem+'-qualification.cir')).write_text(sim.pop('netlist'),encoding='utf-8')
        if not args.test_only:assert sim['passed']
        package=stage/(stem+'.fzpz')
        with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            z.writestr('part.'+stem+'.fzp',xml(f))
            for view,r in views.items():
                data=xml(r);z.writestr(f'svg.{view}.{stem}.svg',data)
                src=stage/f'{stem}-{view}.svg';src.write_bytes(data);render(args.inkscape,src,src.with_suffix('.png'))
        with zipfile.ZipFile(package) as z:assert z.testzip() is None
        receipt.append(dict(filename=package.name,module_id=module,connectors=n,sha256=sha(package),body_mm=body,
            model_elements=len(sp['rows']),unresolved_passives=len(sp['excluded_unresolved']),spice_engine=sim,
            structural_validation=True,runtime_qualified=False,fabrication_qualified=False))
        jobs.append((package,cand/package.name));jobs.append((package,parts/package.name))
        jobs.append((stage/(stem+'.lib'),root/'models'/(stem+'.lib')))
        print('PASS',stem,n,'contacts,',len(sp['rows']),'nominal passives,',sim['passed'],'SPICE engine',flush=True)
    dump(stage/'receipt.json',receipt)
    assert len({r['module_id'] for r in receipt})==len(receipt)
    if args.test_only:
        print('TEST ONLY. No package files overwritten:',stage);return
    # Update only unambiguous installed parts. All old paths are preserved.
    installed=[];status=[]
    if args.appdata and args.appdata.exists():
        files=[p for p in args.appdata.rglob('*') if p.is_file()]
        defs=collections.defaultdict(list)
        for p in files:
            if not p.name.lower().endswith(('.fzp','.fzp.xml')):continue
            try:old=E.parse(p).getroot()
            except (E.ParseError,OSError):continue
            if old.get('moduleId'):defs[old.get('moduleId')].append((p,old))
        for stem,b,module,n,ram in CONFIGS:
            matched=defs[module]
            if len(matched)!=1:
                status.append({'module_id':module,'status':'import required (not found)' if not matched else 'ambiguous; untouched','paths':[str(q[0]) for q in matched]});continue
            fpath,old=matched[0]
            with zipfile.ZipFile(stage/(stem+'.fzpz')) as z:
                fresh=E.fromstring(z.read('part.'+stem+'.fzp'));plan=[]
                oldmap={c.get('id'):(c.findtext('description') or '').split(';')[0].strip() for c in old.findall('./connectors/connector')}
                newmap={c.get('id'):(c.findtext('description') or '').split(';')[0].strip() for c in fresh.findall('./connectors/connector')}
                if oldmap!=newmap:
                    status.append({'module_id':module,'status':'connector identity mismatch; untouched'});continue
                for view in VIEWS:
                    ol=old.find(f'./views/{view}View/layers');nl=fresh.find(f'./views/{view}View/layers')
                    if ol is None or not ol.get('image'):break
                    image=ol.get('image').replace('\\','/');basename=image.rsplit('/',1)[-1]
                    hits=[q for q in files if q.name.casefold()==basename.casefold() and view.casefold() in [s.casefold() for s in q.parts]]
                    near=[q for q in hits if fpath.parent in q.parents]
                    if len(near)==1:hits=near
                    if len(hits)!=1:break
                    nl.set('image',ol.get('image'))
                    src=stage/(stem+'-installed-'+view+'.svg');src.write_bytes(z.read(f'svg.{view}.{stem}.svg'));plan.append((src,hits[0]))
                if len(plan)!=4:
                    status.append({'module_id':module,'status':'installed SVG path unresolved; untouched','fzp':str(fpath)});continue
                src=stage/(stem+'-installed.fzp');src.write_bytes(xml(fresh));plan.append((src,fpath))
                installed+=plan;status.append({'module_id':module,'status':'in-place update staged','fzp':str(fpath)})
    jobs+=installed
    assert len({str(dst).casefold() for _,dst in jobs})==len(jobs)
    backup=root/'rollback'/('arduino-v3-'+stamp);backup.mkdir(parents=True)
    protected={p:sha(p) for p in parts.glob('*.fzpz') if p not in [d for _,d in jobs]}
    log=[]
    for i,(src,dst) in enumerate(jobs):
        prev=backup/(str(i)+'-'+dst.name)
        if dst.exists():shutil.copy2(dst,prev)
        log.append((src,dst,prev,dst.exists()))
    dump(backup/'manifest.json',[{'target':str(dst),'backup':str(prev) if exists else None} for _,dst,prev,exists in log])
    done=[]
    try:
        for src,dst,prev,exists in log:
            done.append((dst,prev,exists));atomic(src,dst)
            assert sha(src)==sha(dst)
        assert all(sha(p)==digest for p,digest in protected.items())
    except BaseException:
        for dst,prev,exists in reversed(done):
            if exists:atomic(prev,dst)
            else:dst.unlink(missing_ok=True)
        raise
    dump(root/'validation'/'arduino-v3-publication.json',{'packages':receipt,'installation':status,'backup':str(backup),'previews':str(stage),'other_parts_preserved':True,'runtime_qualified':False})
    print(json.dumps(status,indent=2));print('PASS: Overwrote three matching packages in',parts);print('Previews:',stage);print('Rollback:',backup)
if __name__=='__main__':main()

'@
$Generator = Join-Path $Root 'generator\repair_arduino_v3.py'
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
if (Test-Path -LiteralPath $Generator) {
    $GeneratorBackup = Join-Path $Root "rollback\generator-v3-$Stamp"
    New-Item -ItemType Directory -Path $GeneratorBackup -Force | Out-Null
    Copy-Item -LiteralPath $Generator -Destination $GeneratorBackup
}
Set-Content -LiteralPath $Generator -Value $Code -Encoding utf8NoBOM
& $Python -m py_compile $Generator
$Arguments = @($Generator, $Root, '--inkscape', $Inkscape, '--ngspice', $Ngspice, '--appdata', $AppData)
if ($PreviewOnly) { $Arguments += '--test-only' }
& $Python @Arguments
if ($PreviewOnly) {
    $Latest = Get-ChildItem -LiteralPath (Join-Path $Root 'validation') -Directory -Filter 'arduino-v3-*' |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    Invoke-Item -LiteralPath $Latest.FullName
} else {
    $Receipt = Get-Content -LiteralPath (Join-Path $Root 'validation\arduino-v3-publication.json') -Raw | ConvertFrom-Json
    $Receipt.packages | Select-Object filename, connectors, model_elements, unresolved_passives | Format-Table -AutoSize
    $Receipt.installation | Select-Object module_id, status | Format-Table -AutoSize
    Invoke-Item -LiteralPath $Receipt.previews
    Invoke-Item -LiteralPath (Join-Path $Root 'parts')
    if (-not $NoLaunch) { Start-Process -FilePath $Fritzing }
}
