bl_info={'name':'Color Cards','version':(1,0,0),'blender':(5,3,0),'category':'Material','location':'3D View / Shader Editor > Sidebar > Color Cards','author':'Codex'}
import bpy,ast,json,re,csv,math,colorsys
from pathlib import Path
from functools import lru_cache
from bpy.props import StringProperty as S, FloatVectorProperty as V, IntProperty as I, BoolProperty as B, EnumProperty as E,PointerProperty as P
from bpy.types import Operator,Panel,PropertyGroup
from mathutils import Vector
from bpy_extras import view3d_utils as view
from bpy_extras.io_utils import ImportHelper
from xml.sax.saxutils import escape
ROOT=Path(__file__).parent
UI=json.loads((ROOT/'ui.json').read_text(encoding='utf8'))
EN_NAMES=json.loads((ROOT/'nippon_en.json').read_text(encoding='utf8'))
def ui(zh,en):return en if english_ui() else zh
def english_ui():
    return not bpy.app.translations.locale.lower().startswith('zh')
def ui_text(text):
    return UI.get(text,text) if english_ui() else text
def english_labels(sc=None):
    sc=sc if sc is not None else bpy.context.scene
    return bool(sc and hasattr(sc,'cc_style') and sc.cc_style.label_lang=='EN')
def out_text(text):
    return UI.get(text,text) if english_labels() else text
def card_name(r,en):
    return EN_NAMES.get(r[1],r[2]) if en and r[0]=='NIPPON_QTC' else r[2]
UI.update({'智能方向':'Smart direction','字号随渲染分辨率调整':'Adaptive render size','安全边距 (%)':'Safe margin (%)','自动备份标注':'Automatic label backups','渲染完成自动导出':'Export after rendering','输出目录':'Output folder','原图路径':'Source image','使用已有图片':'Use an existing image','合成图':'Composite','自定义标注内容':'Customize content','标注内容与预设':'Label content','备注':'Note','显示所有视口标注':'Show all viewport labels'})
def translate_setup():
    terms={(ctx,en):zh for zh,en in UI.items() if en and len(en)<300 for ctx in ('NixxCards',)}
    for zh in ('色卡查询与标注','色卡查询','色卡','千通彩 · 立邦梦幻 1988','千通彩屏幕模拟色','COLOR_HELPER · 本地参考'):
        terms['*',UI[zh]]=zh
    bpy.app.translations.register(__name__,{lang:terms for lang in ('zh_HANS','zh_CN','zh_HANT','zh_TW')})
records=[]
books=[]
handler=None
keymaps=[]
def linear(a):
    return tuple(t/12.92 if t<=.04045 else ((t+.055)/1.055)**2.4 for t in a)
def srgb(a):
    return tuple(round(255*max(0,min(1,12.92*v if v<=.0031308 else 1.055*v**(1/2.4)-.055))) for v in a[:3])
def hx(a):return '#%02X%02X%02X'%srgb(a)
def lab(col):
    r,g,b=col
    def f(t):return t**(1/3) if t>.008856 else 7.787*t+16/116
    x=f((.4124564*r+.3575761*g+.1804375*b)/.95047)
    y=f(.2126729*r+.7151522*g+.072175*b)
    z=f((.0193339*r+.119192*g+.9503041*b)/1.08883)
    return 116*y-16,500*(x-y),200*(y-z)
def norm(s):return re.sub(r'[\s_\-]+','',s.upper())
def config():return Path(bpy.utils.user_resource('CONFIG'))/'nixx_cards.json'
def overrides():
    return json.loads(config().read_text(encoding='utf8')) if config().exists() else {}
from time import monotonic
def de(p,q):
    L,a,b=p;l,x,y=q
    C=((math.hypot(a,b)+math.hypot(x,y))/2)**7
    g=1+.5*(1-math.sqrt(C/(C+25**7)))
    A=a*g;X=x*g
    c=math.hypot(A,b);d=math.hypot(X,y)
    h=math.degrees(math.atan2(b,A))%360;j=math.degrees(math.atan2(y,X))%360
    dh=j-h
    H=(h+j)/2
    if not c*d:dh=0;H=h+j
    elif abs(dh)>180:
        dh+=360 if dh<0 else -360
        H+=180 if H<180 else -180
    co=lambda z:math.cos(math.radians(z))
    T=1-.17*co(H-30)+.24*co(2*H)+.32*co(3*H+6)-.20*co(4*H-63)
    u=((L+l)/2-50)**2;v=(c+d)/2
    dl=(l-L)/(1+.015*u/math.sqrt(20+u))
    dc=(d-c)/(1+.045*v)
    dh=2*math.sqrt(c*d)*math.sin(math.radians(dh/2))/(1+.015*v*T)
    rt=-2*math.sqrt(v**7/(v**7+25**7))*math.sin(math.radians(60*math.exp(-((H-275)/25)**2)))
    return math.sqrt(dl*dl+dc*dc+dh*dh+rt*dc*dh)
storefile=lambda:config().with_name('nixx_palette2.json')
def saveprefs():
    tmp=storefile().with_suffix('.tmp')
    tmp.write_text(json.dumps(prefs,ensure_ascii=False),'utf8')
    tmp.replace(storefile())
try:prefs=json.loads(storefile().read_text('utf8'))
except Exception:prefs={}
def remember(i):
    if i<0:return
    key='|'.join(records[i][:2])
    prefs['recent']=([key]+[v for v in prefs.get('recent',[]) if v!=key])[:24]
    saveprefs()
def ensure_book(book):
    if book not in lazy:return
    rows=lazy[book] if isinstance(lazy[book],dict) else ast.literal_eval(lazy[book])
    for code,values in rows.items():
        rgb=linear(tuple(map(float,values.split(','))))
        lookup[book,code.strip()]=len(records)
        records.append((book,code.strip(),'','',rgb,lab(rgb),norm(code),'',False))
    del lazy[book]
lazy={}
def load():
    lazy.clear()
    global lookup
    extra=overrides()
    records.clear()
    for code,name,url,h in json.loads((ROOT/'nippon.json').read_text(encoding='utf8')):
        rgb=linear([x/255 for x in bytes.fromhex(h[1:])])
        pg=next((extra.get(b+'|'+code,{}).get('page') for b in ('NIPPON_QTC','NIPPON','NIPPON_PACK') if extra.get(b+'|'+code,{}).get('page')),'')
        records.append(('NIPPON_QTC',code,name,pg,rgb,lab(rgb),norm(code+' '+name+' '+EN_NAMES[code]),url,False))
    pb=ROOT/'pantone.json'
    if pb.is_file():
        for k,v in json.loads(pb.read_text(encoding='utf8')).items():lazy[k]=v
    db=next((Path(p)/'COLOR_HELPER'/'color_data.py' for p in bpy.utils.script_paths(subdir='addons') if (Path(p)/'COLOR_HELPER'/'color_data.py').is_file()),None)
    if db:
        source=db.read_text(encoding='utf-8-sig')
        for match in re.finditer(r'(?m)^color_data_(PANTONE_\w+)\s*=\s*(\{[^}]*\})',source):
            lazy.setdefault(match[1],match[2])
    lookup={r[:2]:i for i,r in enumerate(records)}
    books[:]=[('NIPPON_QTC',UI['千通彩 · 立邦梦幻 1988'],UI['千通彩屏幕模拟色'])]
    books.extend((key,key.replace('_',' '),UI['COLOR_HELPER · 本地参考']) for key in sorted(lazy))
    results.cache_clear()
@lru_cache(40)
def results(book,q):
    ensure_book(book)
    q=q.strip()
    src=[i for i,r in enumerate(records) if r[0]==book]
    rgb=None
    if re.fullmatch('#[a-fA-F0-9]{6}',q):rgb=bytes.fromhex(q[1:])
    elif re.fullmatch(r'\d{1,3}\s*[,，]\s*\d{1,3}\s*[,，]\s*\d{1,3}',q):
        rgb=list(map(int,re.split('[,，]',q)))
        if max(rgb)>255:return []
    if rgb is not None:
        ref=lab(linear([t/255 for t in rgb]))
        return sorted(src,key=lambda i:de(ref,records[i][5]))
    if q.startswith(('页','P:','p:')):return [i for i in src if records[i][3]==q.lstrip('页Pp:')]
    q=norm(q)
    if not q:return src
    return sorted([i for i in src if q in records[i][6]],key=lambda i:norm(records[i][1])!=q)
def reset(self,c):self.page=0;self.pick=0
def get(c):return c.window_manager.cc_picker
def rowid(s,n=None):
    ids=results(s.book,s.query)
    if not ids:return -1
    return ids[min(len(ids)-1,s.page*6+(s.pick if n is None else n))]
def swatch(i):
    def read(self):
        n=rowid(self,i)
        return records[n][4] if n>=0 else (0.,0.,0.)
    return V(translation_context='NixxCards',name='Drag to a color field',description='Drag this read-only swatch to a material or node color field',subtype='COLOR',size=3,min=0,max=1,get=read,set=lambda self,v:None)
def settop(s,value):
    if prefs.get('top',True)==bool(value):return
    prefs['top']=bool(value)
    saveprefs()
    if active:stop(bpy.context)
def librarychip(i):
    def value(s):
        color=palette_colors.get((s.as_pointer(),i))
        return color or (0.,0.,0.)
    return V(size=3,subtype='COLOR',min=0,max=1,get=value,set=lambda s,v:None)
palette_colors={}
class CC_Picker(PropertyGroup):
    for j in range(6):__annotations__['chiplib'+str(j)]=librarychip(j)
    library:B(translation_context='NixxCards',name='Favorites, recent & project colors')
    top:B(translation_context='NixxCards',name='Show header toggle',get=lambda s:prefs.get('top',True),set=settop)
    mode:E(translation_context='NixxCards',name='Palette',update=lambda s,c:setattr(s,'offset',0),items=[('fav','Favorites',''),('recent','Recent',''),('project','Project','')])
    offset:I(min=0)
    book:E(translation_context='NixxCards',name='Library',items=lambda self,c:books,update=reset)
    query:S(translation_context='NixxCards',name='Code, Chinese or English name, #HEX or R,G,B',options={'TEXTEDIT_UPDATE'},update=reset)
    page:I(min=0)
    pick:I(min=0,max=5)
    sample:V(translation_context='NixxCards',name='Sample',size=3,subtype='COLOR',min=0,max=1)
    material:B(translation_context='NixxCards',name='Sample surface or image texture',description='Sample the image at the UV point or use the base color and match the current library. Disable to use the selected swatch',default=True)
    reference:V(translation_context='NixxCards',name='Original sRGB',subtype='COLOR_GAMMA',size=3,min=0,max=1,get=lambda self:tuple(k/255 for k in srgb(records[rowid(self)][4])) if rowid(self)>=0 else (0.,0.,0.),set=lambda self,v:None)
    for n in range(6):__annotations__['chip'+str(n)]=swatch(n)
import os
from functools import lru_cache
class CC_Placement(PropertyGroup):
    camera:P(type=bpy.types.Object)
    delta:V(size=2)
    frame_scale:bpy.props.FloatProperty()
    frame_height:bpy.props.FloatProperty()
    left_origin:B()
    visible:B(default=True)

zoom_refs={}
def zoom_reset(s,c):
    zoom_refs.clear()
    if c and c.screen:redraw(c)
def factor(c,rv):
    if not c.scene.cc_style.zoom or rv.view_perspective=='CAMERA':return 1.
    key=(c.scene.session_uid,rv.as_pointer(),rv.view_perspective)
    dist=max(.00001,rv.view_distance)
    return min(8,max(.1,zoom_refs.setdefault(key,dist)/dist))
class CC_Style(PropertyGroup):
    label_lang:E(translation_context='NixxCards',name='Label language',items=[('ZH','简体中文',''),('EN','English','')],default='ZH',update=lambda s,c:redraw(c) if c and c.screen else None)
    prefix:S(translation_context='NixxCards',name='Number prefix',default='A')
    smart:B(translation_context='NixxCards',name='Smart direction',default=True)
    fit:B(translation_context='NixxCards',name='Adaptive render size',default=True)
    margin:bpy.props.FloatProperty(translation_context='NixxCards',name='Safe margin (%)',min=0,max=30,default=0,precision=1)
    autosave:B(translation_context='NixxCards',name='Automatic label backups',default=True)
    export_auto:B(translation_context='NixxCards',name='Export after rendering',default=False)
    output_dir:S(translation_context='NixxCards',name='Output folder',subtype='DIR_PATH')
    original:S(translation_context='NixxCards',name='Source image',subtype='FILE_PATH')
    include_png:B(name='PNG',default=True)
    include_svg:B(name='SVG',default=True)
    include_pdf:B(name='PDF')
    include_mix:B(translation_context='NixxCards',name='Composite')
    use_file:B(translation_context='NixxCards',name='Use an existing image')
    custom:B(translation_context='NixxCards',name='Customize content')
    content:B(translation_context='NixxCards',name='Label content')
    for item in ('lookup','basic','layout','schedule','list','output','shortcuts','place'):
        __annotations__['open_'+item]=B(default=item in {'place'})
    for key in ('chip','brand','code','name','number','hex','rgb','material','object','note','image'):
        __annotations__['field_'+key]=B(default=key in {'chip','brand','code','name','number','hex'})
    view_size:bpy.props.FloatProperty(translation_context='NixxCards',name='Viewport label size',description='Only affects non-camera views, not camera previews or renders',min=.25,max=4,default=1,step=5,precision=2,update=lambda s,c:redraw(c) if c.screen else None)
    zoom:B(translation_context='NixxCards',name='Scale with view',description='Only affects non-camera views. Camera previews always use render scale',update=zoom_reset)
    tools:B(translation_context='NixxCards',name='Interaction, checks & backups')
    snap:B(translation_context='NixxCards',name='Snap while dragging',default=True)
    hover:B(translation_context='NixxCards',name='Highlight on hover',default=True)
    backdrop:S(translation_context='NixxCards',name='Background reference image',subtype='FILE_PATH')
    auto:B(translation_context='NixxCards',name='Auto black or white text')
    border:V(translation_context='NixxCards',name='Border',size=3,subtype='COLOR_GAMMA',min=0,max=1,default=(1,1,1))
    thick:I(translation_context='NixxCards',name='Border width',default=1,min=1,max=6)
    radius:I(translation_context='NixxCards',name='Corner radius',min=0,max=22)
    alpha:bpy.props.FloatProperty(translation_context='NixxCards',name='Background opacity',min=0,max=1,default=1)
    chip:I(translation_context='NixxCards',name='Swatch size',default=32,min=10,max=36)
    pad:I(translation_context='NixxCards',name='Horizontal padding',default=7,min=2,max=30)
    spacing:I(translation_context='NixxCards',name='Extra line spacing',default=0,min=-3,max=5)
    route:E(translation_context='NixxCards',name='Leader',items=[('ELBOW','Elbow',''),('LINE','Straight',''),('FREE','Free bend','')])
    end:E(translation_context='NixxCards',name='Endpoint',items=[('DOT','Dot',''),('RING','Ring',''),('ARROW','Arrow','')])
    preset:S(translation_context='NixxCards',name='Custom name',default='')
    separate:B(translation_context='NixxCards',name='Per-camera layout',default=True,description='Store positions and visibility per camera. Disable to share positions')
    font:E(translation_context='NixxCards',name='Font',items=[('msyh.ttc','Microsoft YaHei',''),('msyhbd.ttc','Microsoft YaHei Bold',''),('simhei.ttf','SimHei',''),('simsun.ttc','SimSun',''),('CUSTOM','Custom font','Choose a TTF, OTF or TTC file')])
    path:S(translation_context='NixxCards',name='Font file',subtype='FILE_PATH')
    size:I(translation_context='NixxCards',name='Font size',min=9,max=40,default=14)
    text:V(translation_context='NixxCards',name='Text',subtype='COLOR_GAMMA',size=3,min=0,max=1,default=(1,1,1))
    lead:V(translation_context='NixxCards',name='Leader',subtype='COLOR_GAMMA',size=3,min=0,max=1,default=(1,1,1))
    bg:V(translation_context='NixxCards',name='Background',subtype='COLOR_GAMMA',size=3,min=0,max=1,default=(.078,.094,.129))
    weight:bpy.props.FloatProperty(translation_context='NixxCards',name='Line width',min=.5,max=8,default=1)
    gap:I(translation_context='NixxCards',name='Gap',min=0,max=80,default=10)
    expanded:B(translation_context='NixxCards',name='Label style')
    only:B(translation_context='NixxCards',name='New labels in this camera only',default=False)
    scope:E(translation_context='NixxCards',name='Schedule scope',items=[('TAGS','All labels',''),('CAM','Current camera labels',''),('SCENE','Scene materials and labels','')],default='SCENE')

def fontfile(st):
    p=Path(bpy.path.abspath(st.path)) if st.font=='CUSTOM' and st.path else Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/st.font
    for f in [p,Path('C:/Windows/Fonts/msyh.ttc'),Path('/System/Library/Fonts/PingFang.ttc'),Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')]:
        if f.is_file() and f.suffix.lower() in ('.ttf','.ttc','.otf'):return str(f)
    return ''
@lru_cache(12)
def font_id(p):
    import blf
    return max(0,blf.load(p)) if p else 0
def title(t):return (t.number+'  ' if t.number else '')+display(t)
def fields(t,st):
    if not st.custom:return title(t),description(t)
    r=findcard(t)
    first=[];second=[]
    if st.field_number:first.append(t.number)
    if r:
        nip=r[0]=='NIPPON_QTC'
        if st.field_brand:first.append(('NIPPON' if english_labels() else '立邦') if nip else 'PANTONE')
        if st.field_code:first.append(r[1].removeprefix('PANTONE '))
        if st.field_name:first.append((getattr(t,'en_title','').strip() if english_labels() else '') or (card_name(r,english_labels()) if nip else (r[1] if not st.field_code else '')))
    elif st.field_name:first.append(display(t))
    if st.field_hex:second.append(hx(t.rgb))
    if st.field_rgb:second.append('RGB(%d, %d, %d)'%srgb(t.rgb))
    if st.field_material:second.append(t.material_name)
    if st.field_object and t.obj:second.append(t.obj.name)
    if st.field_note:second.append(t.note)
    a,b='  '.join(filter(None,first)),'  '.join(filter(None,second))
    if r and hx(t.rgb)!=hx(r[4]):
        if a:a='≈ '+a.lstrip('≈ ')
        elif b:b='≈ '+b.lstrip('≈ ')
    return a,b
def lines(t,st):
    a,b=fields(t,st)
    if not a or not b:return [(a or b,-5,14)]
    return [(a,3+st.spacing/2,14),(b,-15-st.spacing/2,13)]
def showchip(st):return not st.custom or st.field_chip
def tx(st):return st.pad+(st.chip+st.pad+2 if showchip(st) else 0)+(st.chip+st.pad if st.custom and st.field_image else 0)
def width_of(t,st):
    return measured(*fields(t,st),fontfile(st),tx(st),st.custom)
@lru_cache(2048)
def measured(first,second,fp,start,custom=False):
    import blf
    f=font_id(fp)
    w=max(54,start+8) if custom else 190
    for txt,sz in [(first,14),(second,13 if first else 14)]:
        blf.size(f,sz)
        w=max(w,math.ceil(blf.dimensions(f,txt)[0])+start+16)
    return w
def camera_mode(c):
    v=c.space_data
    return bool(c.scene.camera and v and v.type=='VIEW_3D' and v.camera==c.scene.camera and v.region_3d.view_perspective=='CAMERA' and c.scene.camera.data.type in {'PERSP','ORTHO'} and not c.scene.render.use_multiview)
def placement(t,scene,create=False):
    if not scene.cc_style.separate or not scene.camera:return t
    for p in t.positions:
        if p.camera==scene.camera:return p
    if not create:return t
    p=t.positions.add()
    p.camera=scene.camera
    p.delta=t.delta
    p.frame_scale=t.frame_scale
    p.frame_height=t.frame_height
    p.left_origin=t.left_origin
    p.visible=not t.only_cam or t.only_cam==scene.camera
    return p
def visible_cam(t,scene):
    p=placement(t,scene)
    if p!=t:return p.visible
    return not scene.cc_style.separate or not t.only_cam or t.only_cam==scene.camera

def setplace(t,scene,cam,x,y,fw,fh):
    screens.clear()
    p=placement(t,scene,True) if cam else t
    p.delta=(x,y)
    p.frame_scale=fw
    p.frame_height=fh
    p.left_origin=True

def arrange(c,op):
    scene=c.scene
    st=scene.cc_style
    cam=camera_mode(c)
    if cam:
        W,H,items=render_tags(c)
        fw,fh=dimensions(scene)[:2]
    else:
        reg=next(r for r in c.area.regions if r.type=='WINDOW')
        W,H=reg.width,reg.height
        fw=fh=0
        items=list(screen_tags(c,reg,c.space_data.region_3d))
    if not items:raise ValueError(ui_text('当前画面没有可排版的标注'))
    moving=sorted([it for it in items if not it[0].locked],key=lambda it:it[1][3])
    if not moving:raise ValueError(ui_text('请先解除标注锁定'))
    fixed=[(v[4],v[3],v[5],23*k) for t,v,k in items if t.locked]
    margin=min(W,H)*st.margin/100+6*max(k for _,_,k in items)
    gap=st.gap*max(k for _,_,k in items)
    left=min(v[4] for _,v,k in moving)
    right=max(v[4]+v[5] for _,v,k in moving)
    maxw=max(v[5] for _,v,k in moving)
    left=min(left,W-margin-maxw)
    right=max(right,margin+maxw)
    lo,hi=moving[0][1][3],moving[-1][1][3]
    if op=='SPACE':
        if len(moving)<2:raise ValueError(ui_text('至少需要两条未锁定标注'))
        half=23*max(k for _,_,k in moving)
        span=max(hi-lo,(2*half+gap)*(len(moving)-1))
        if span>H-2*(margin+half):raise ValueError(ui_text('高度不足，请减小字号或间距'))
        lo=max(margin+half,min((hi+lo-span)/2,H-margin-half-span))
    paths=[((a,b),(x,y)) for t,(a,b,x,y,_,_),k in items if t.locked]
    def side(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def crosses(p,q):
        return sum(side(p,q,u)*side(p,q,v)<0 and side(u,v,p)*side(u,v,q)<0 for u,v in paths)
    misses=0
    for i,(t,(a,b,_,y,x,w),k) in enumerate(moving):
        h=23*k
        if op=='LEFT':x=left
        elif op=='RIGHT':x=right-w
        elif op=='SPACE':y=lo+i*span/(len(moving)-1)
        elif op=='AVOID':
            xs=[x,a+32*k,a-w-32*k,margin,W-w-margin]
            ys=[y,b,h+margin,H-h-margin]
            for u,v,d,j in fixed:
                xs.extend((u+d+gap,u-w-gap))
                ys.extend((v+j+h+gap,v-j-h-gap))
            def free(xx,yy):
                return all(xx+w+gap<=u+.01 or u+d+gap<=xx+.01 or abs(yy-v)+.01>=h+j+gap for u,v,d,j in fixed)
            choices=sorted(((xx-x)**2+(yy-y)**2,xx,yy) for xx in set(xs) for yy in set(ys) if 0<=xx<=W-w and h<=yy<=H-h)
            hit=next(((u,v) for _,u,v in choices if free(u,v) and not (u-4*k<a<u+w+4*k and abs(v-b)<h+4*k)),None)
            if hit:
                candidates=[hit]
                for _,u,v in choices:
                    if len(candidates)>=12:break
                    if free(u,v) and not (u-4*k<a<u+w+4*k and abs(v-b)<h+4*k):candidates.append((u,v))
                x,y=min(candidates,key=lambda z:crosses((a,b),(z[0] if a<z[0]+w/2 else z[0]+w,z[1])))
                paths.append(((a,b),(x if a<x+w/2 else x+w,y)))
            else:misses+=1
        fixed.append((x,y,w,h))
        z=1 if cam else factor(c,c.space_data.region_3d)
        setplace(t,scene,cam,(x-a)/z,(y-b)/z,fw,fh)
    return misses

class CC_OT_layout(Operator):
    bl_idname='ccard.layout'
    bl_translation_context='NixxCards'
    bl_label='Arrange labels'
    bl_options={'UNDO'}
    op:S()
    idx:I()
    def execute(self,c):
        try:
            if self.op=='HIDE':
                t=c.scene.cc_tags[self.idx]
                p=placement(t,c.scene,True)
                if p==t:return {'CANCELLED'}
                p.visible=not p.visible
            elif self.op=='RESET':
                for t in c.scene.cc_tags:
                    if t.locked:continue
                    for i,p in enumerate(t.positions):
                        if p.camera==c.scene.camera:
                            t.positions.remove(i);break
            else:
                miss=arrange(c,self.op)
                if miss:self.report({'WARNING'},(f'{miss} labels do not fit. Reduce font size or move them manually' if english_ui() else f'{miss} 条标注空间不足，请调整字号或手动移动'))
            redraw(c)
            return {'FINISHED'}
        except Exception as e:self.report({'WARNING'},str(e));return {'CANCELLED'}
def button(l,op,txt,index=0):
    b=l.operator('ccard.layout',text=txt);b.op=op;b.idx=index

restoring=False
def focus(self,c):
    if self.expanded and c and c.screen and not restoring:
        for t in c.scene.cc_tags:t['chosen']=t==self
        redraw(c)
class CC_Tag(PropertyGroup):
    expanded:B(translation_context='NixxCards',name='Expand label details',default=False,update=focus)
    chosen:B(translation_context='NixxCards',name='Select',options={'SKIP_SAVE'},update=lambda s,c:redraw(c) if c.screen else None)
    bend:V(translation_context='NixxCards',name='Bend offset',size=2,default=(16,0))
    face:I(default=-1)
    follow:B(translation_context='NixxCards',name='Track surface color')
    book:S()
    code:S()
    note:S(translation_context='NixxCards',name='Note')
    en_title:S(translation_context='NixxCards',name='English title (blank for auto)')
    number:S(translation_context='NixxCards',name='Number')
    positions:bpy.props.CollectionProperty(type=CC_Placement)
    only_cam:P(type=bpy.types.Object)
    material_name:S()
    obj:P(type=bpy.types.Object)
    local:V(size=3)
    delta:V(size=2)
    title:S()
    detail:S()
    rgb:V(size=3,subtype='COLOR')
    enabled:B(translation_context='NixxCards',name='Show label',description='Show in all views and exports, subject to camera visibility',default=True,update=lambda self,c:redraw(c) if c.screen else None)
    locked:B(translation_context='NixxCards',name='Lock label',description='Disable Alt-drag while allowing numeric offsets',default=False)
    left_origin:B(default=False,options={'HIDDEN'})
    frame_scale:bpy.props.FloatProperty(default=0)
    frame_height:bpy.props.FloatProperty(default=0)
    image_name:S()
    match_hex:S()
def socket(mat):
    if not mat or not mat.node_tree:return None
    nodes=mat.node_tree.nodes
    bs=[n for n in nodes if n.type=='BSDF_PRINCIPLED']
    if nodes.active in bs:return nodes.active.inputs.get('Base Color')
    if len(bs)==1:return bs[0].inputs.get('Base Color')
def readcolor(m):
    if not m:raise ValueError(ui_text('未找到材质'))
    slot=socket(m)
    if not m.node_tree:return m.diffuse_color[:3]
    if not slot or slot.is_linked:raise ValueError(ui_text('请选择单个原理化 BSDF，基础色不能接贴图'))
    return slot.default_value[:3]
def paint(m,r):
    old=readcolor(m)
    slot=socket(m)
    if slot:slot.default_value=(*r[4],slot.default_value[3])
    m.diffuse_color=(*r[4],m.diffuse_color[3])
    m['色卡编号']=r[0]+' '+r[1]
    m['色卡HEX']=hx(r[4])
def label(r):
    if r[0].startswith('PANTONE'):return 'PANTONE '+r[1].removeprefix('PANTONE ')
    return '立邦 '+r[1]+' '+r[2]
def label_for(r,en):
    if not en or r[0]!='NIPPON_QTC':return label(r)
    return 'NIPPON '+r[1]+' '+card_name(r,True)
def list_title(t):
    r=findcard(t)
    if r and r[0]=='NIPPON_QTC':
        name=card_name(r,english_labels(getattr(t,'id_data',None)))
        return name+'  '+title(t).replace(name,'').strip()
    return title(t)
def findcard(t):
    ensure_book(t.book)
    if t.book.startswith('PANTONE') or 'PANTONE' in t.title.upper():
        idx=lookup.get((t.book,t.code))
        return records[idx] if idx is not None else None
    code=t.code
    if not code:
        code=next((v for v in t.title.split() if ('NIPPON_QTC',v) in lookup),'')
    idx=lookup.get(('NIPPON_QTC',code))
    return records[idx] if idx is not None else records[results('NIPPON_QTC',hx(t.rgb))[0]]
def display(t):
    r=findcard(t)
    if not r or r[0]!='NIPPON_QTC':return t.title
    en=english_labels(getattr(t,'id_data',None))
    name=card_name(r,en)
    text=t.title
    if en:
        override=getattr(t,'en_title','').strip()
        if override:return override
        text=text.replace(r[2],name).replace('立邦','NIPPON').replace('NIPPON QTC','NIPPON')
    return text if name in text else (text+' '+name).strip()
def description(t):
    r=findcard(t)
    if r and r[0]=='NIPPON_QTC' and english_labels(getattr(t,'id_data',None)):
        return t.detail.replace(r[2],card_name(r,True)).replace('立邦','NIPPON')
    return t.detail
def translated_title(t):
    return english_labels(getattr(t,'id_data',None)) and not t.book.startswith('PANTONE')
def migrate(sc):
    for t in sc.cc_tags:
        r=findcard(t)
        if not r or t.book=='NIPPON_QTC' or 'NIPPON' not in t.title:continue
        t.book=r[0];t.code=r[1];t.match_hex=hx(r[4])
        if 'NIPPON' in t.title:t.title=('≈ ' if hx(t.rgb)!=t.match_hex else '')+label(r)
        if not t.detail or t.detail.startswith(r[2]):t.detail=detail(r).replace(hx(r[4]),hx(t.rgb))
def detail(r):return '  '.join(t for t in (('P.'+r[3]) if r[3] else '',hx(r[4])) if t)
def redraw(c):
    screens.clear()
    for area in c.screen.areas:
        if area.type in ('VIEW_3D','NODE_EDITOR'):area.tag_redraw()
class CC_OT_do(Operator):
    bl_idname='ccard.do'
    bl_translation_context='NixxCards'
    bl_label='Color card action'
    bl_options={'UNDO'}
    op:S()
    num:I()
    def execute(self,c):
        s=get(c);i=rowid(s);a=self.op
        m=getattr(c.object,'active_material',None)
        try:
            if a=='pick':s.pick=self.num;remember(rowid(s))
            elif a=='page':s.page+=self.num;s.pick=0
            elif a=='sample':s.query=hx(s.sample)
            elif a=='read':s.query=hx(readcolor(m))
            elif a=='copy':c.window_manager.clipboard=hx(records[i][4])
            elif a=='apply':
                if not c.object or not hasattr(c.object.data,'materials'):raise ValueError(ui_text('请选择带材质的模型'))
                if not m:
                    m=bpy.data.materials.new(label(records[i]));m.use_nodes=True
                    if c.object.material_slots:c.object.active_material=m
                    else:c.object.data.materials.append(m)
                paint(m,records[i]);remember(i)
                self.report({'INFO'},ui_text('已应用到 ')+m.name)
            elif a in ('expand','collapse'):
                for tag in c.scene.cc_tags:tag['expanded']=a=='expand'
            elif a=='del':backup(c.scene);c.scene.cc_tags.remove(self.num)
            redraw(c)
            return {'FINISHED'}
        except Exception as ex:
            self.report({'WARNING'},str(ex));return {'CANCELLED'}
def action(l,t,op,num=0):
    b=l.operator('ccard.do',text=t);b.op=op;b.num=num
class CC_OT_page(Operator):
    bl_idname='ccard.page'
    bl_translation_context='NixxCards'
    bl_label='Set printed page'
    page:S(translation_context='NixxCards',name='Page',description='Enter the physical swatch book page. Leave blank to clear')
    def invoke(self,c,e):
        r=records[rowid(get(c))]
        self.page=r[3]
        return c.window_manager.invoke_props_dialog(self)
    def execute(self,c):
        r=records[rowid(get(c))]
        data=overrides()
        data.setdefault(r[0]+'|'+r[1],{})['page']=self.page.strip()
        tmp=config().with_suffix('.tmp')
        tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
        tmp.replace(config())
        load();reset(get(c),c);redraw(c)
        return {'FINISHED'}
class CC_OT_csv(Operator,ImportHelper):
    bl_idname='ccard.import_meta'
    bl_translation_context='NixxCards'
    bl_label='Import color CSV'
    filename_ext='.csv'
    filter_glob:S(default='*.csv',options={'HIDDEN'})
    def execute(self,c):
        try:
            previous=get(c).book;extra=overrides();count=0
            with open(self.filepath,encoding='utf-8-sig',newline='') as f:
                for r in csv.DictReader(f):
                    code=(r.get('色号') or r.get('Code') or '').strip()
                    page=(r.get('页码') or r.get('Page') or '').strip()
                    if ('NIPPON_QTC',code) not in lookup or not page:continue
                    extra.setdefault('NIPPON_QTC|'+code,{})['page']=page
                    count+=1
            tmp=config().with_suffix('.tmp')
            tmp.write_text(json.dumps(extra,ensure_ascii=False),encoding='utf8')
            tmp.replace(config())
            load();get(c).book=previous;reset(get(c),c);redraw(c)
            self.report({'INFO'},(f'Read {count} rows' if english_ui() else f'已读取 {count} 行'))
            return {'FINISHED'}
        except Exception as e:self.report({'ERROR'},str(e));return {'CANCELLED'}
def project(reg,rv,point):
    return view.location_3d_to_region_2d(reg,rv,point)
def scale_for(sc,w,h):
    return (max(.86,min(w/1920,h/1080)) if sc.cc_style.fit else 1)*sc.cc_size*sc.cc_style.size/14
def label_scale(sc,w,h,W,H,width):
    margin=min(W,H)*sc.cc_style.margin/100
    return min(scale_for(sc,w,h),(W-2*margin)/(width+10),(H-2*margin)/58)
def safe_box(st,W,H,a,b,left,y,width,k):
    m=min(W,H)*st.margin/100
    lo=m+3*k;hi=W-m-width-3*k
    bottom=m+28*k;top=H-m-28*k
    if hi<lo:lo=hi=max(0,(W-width)/2)
    if top<bottom:bottom=top=H/2
    clamp=lambda v:max(lo,min(hi,v))
    l=clamp(left);cy=max(bottom,min(top,y))
    if st.smart and l-10*k<a<l+width+10*k and abs(cy-b)<31*k:
        options=[x for x in (a+24*k,a-width-24*k) if lo<=x<=hi]
        if options:l=min(options,key=lambda x:abs(x-left))
        else:
            ys=[v for v in (b+34*k,b-34*k) if bottom<=v<=top]
            if ys:cy=min(ys,key=lambda v:abs(v-y))
    return l if a<l+width/2 else l+width,cy,l
def layout_tag(t,reg,rv,z=1):
    if not t.enabled or not valid(t,bpy.context.scene):return
    pos=project(reg,rv,t.obj.matrix_world@Vector(t.local))
    if pos is None or not (0<=pos.x<reg.width and 0<=pos.y<reg.height):return
    x=pos.x+t.delta[0]*z;y=pos.y+t.delta[1]*z
    st=bpy.context.scene.cc_style
    w=width_of(t,st)*st.size/14*z*st.view_size
    left=x if t.left_origin or t.delta[0]>=0 else x-w
    x,y,left=safe_box(st,reg.width,reg.height,pos.x,pos.y,left,y,w,st.size/14*z*st.view_size)
    return pos.x,pos.y,x,y,left,w
screens={}
def screen_tags(c,reg,rv):
    sc=c.scene;st=sc.cc_style
    key=(reg.as_pointer(),rv.as_pointer())
    now=monotonic()
    cached=screens.get(key)
    matrix=tuple(tuple(r) for r in rv.perspective_matrix)
    aspects=(st.chip,st.spacing,st.pad,st.font,st.path,st.fit,st.separate,sc.render.resolution_x,sc.render.resolution_y,sc.render.resolution_percentage)
    if st.custom:aspects+=tuple(getattr(st,'field_'+k) for k in field_names)
    signature=(aspects,matrix,rv.view_distance,rv.view_perspective,reg.width,reg.height,sc.session_uid,len(sc.cc_tags),sc.frame_current,st.zoom,st.view_size,st.size,st.margin,st.smart,st.label_lang,st.custom,sc.cc_size)
    if cached and signature==cached[0] and now-cached[1]<.12:
        try:
            if all(t.enabled and t.obj for t,v,k in cached[2]):return iter(cached[2])
        except ReferenceError:pass
    data=list(project_tags(c,reg,rv))
    if len(screens)>24:screens.clear()
    screens[key]=signature,now,data
    return iter(data)
def project_tags(c,reg,rv):
    camera_preview=False
    if rv.view_perspective=='CAMERA' and c.space_data.camera==c.scene.camera and c.scene.camera and not c.scene.render.use_multiview and c.scene.camera.data.type in {'ORTHO','PERSP'}:
        fw,fh=frame_size(c,reg,rv)
        if fw>0 and fh>0:
            cam=c.scene.camera
            corners=[project(reg,rv,cam.matrix_world.normalized()@x) for x in cam.data.view_frame(scene=c.scene)]
            W,H,ox,oy,_,_=dimensions(c.scene)
            sx,sy=fw/W,fh/H
            bx=min(p.x for p in corners)+ox*sx
            by=min(p.y for p in corners)+oy*sy
            camera_preview=True
            items=render_tags(c)[2]
    z=factor(c,rv)
    if not camera_preview:items=((t,layout_tag(t,reg,rv,z),c.scene.cc_style.size/14*z*c.scene.cc_style.view_size) for t in c.scene.cc_tags if t.enabled and t.obj and t.obj.visible_get(viewport=c.space_data))
    for t,data,k in items:
        if not data or (camera_preview and not t.obj.visible_get(viewport=c.space_data)):continue
        a,b,x,y,left,w=data
        if camera_preview:
            a,b,x,y,left,w=bx+a*sx,by+b*sy,bx+x*sx,by+y*sy,bx+left*sx,w*sx
            k*=sy
        yield t,(a,b,x,y,left,w),k

def label_hit(c,entry,mx,my):
    import blf
    t,(a,b,x,y,left,w),k=entry
    font=font_id(fontfile(c.scene.cc_style))
    if not (left<=mx<=left+w and y-23*k<=my<=y+23*k):return False
    if c.scene.cc_dark or min(mx-left,left+w-mx,23*k-abs(my-y))<=2:return True
    st=c.scene.cc_style
    if left+st.pad*k<=mx<=left+tx(st)*k and abs(my-y)<=st.chip*k/2:return True
    for line,dy,size in lines(t,st):
        if not line:continue
        blf.size(font,max(1,round(size*k)))
        width,height=blf.dimensions(font,line)
        if left+(tx(st)-2)*k<=mx<=left+(tx(st)+2)*k+width and y+(dy-4)*k<=my<=y+(dy+2)*k+height:return True
    return False

class CC_OT_drag(Operator):
    bl_idname='ccard.drag'
    bl_translation_context='NixxCards'
    bl_label='Move color label'
    bl_description='Alt-drag to move. Release to confirm. Esc or right-click to restore'
    bl_options={'UNDO','BLOCKING','INTERNAL'}
    @classmethod
    def poll(cls,c):
        return bool(c.mode!='EDIT_MESH' and c.area and c.area.type=='VIEW_3D' and c.region and c.region.type=='WINDOW' and c.region_data and c.scene and c.scene.cc_show and len(c.scene.cc_tags))
    def invoke(self,c,e):
        mx,my=e.mouse_region_x,e.mouse_region_y
        entries=list(screen_tags(c,c.region,c.region_data))
        for entry in reversed(entries):
            t,(a,b,x,y,l,w),k=entry
            st=c.scene.cc_style
            anchor=math.hypot(mx-a,my-b)<=7
            elbow=st.route=='FREE' and math.dist((mx,my),knee(t,st,x,y,l,k))<=7
            if not (anchor or elbow or label_hit(c,entry,mx,my)):continue
            if not e.alt:
                if e.shift:
                    t.chosen=not t.chosen;redraw(c);return {'FINISHED'}
                if e.value=='DOUBLE_CLICK':
                    bpy.ops.ccard.edit('INVOKE_DEFAULT',idx=next(i for i,v in enumerate(c.scene.cc_tags) if v==t));return {'FINISHED'}
                return {'PASS_THROUGH'}
            if t.locked:return {'PASS_THROUGH'}
            self.owner=t;self.anchor=anchor;self.elbow=elbow
            self.zoom=factor(c,c.region_data);self.scale=k;self.sign=-1 if x==l else 1;self.bend=tuple(t.bend)
            self.origin=(mx,my);self.changed=False
            self.cam=camera_mode(c) and st.separate
            self.frame=frame_size(c,c.region,c.region_data) if camera_mode(c) else (0,0)
            self.items=[];self.fixed=[];self.box=(l,y,w);self.point=(a,b)
            for v,(u,z,_,cy,left,width),_ in entries:
                if v==t or (not anchor and not elbow and t.chosen and v.chosen and not v.locked):
                    p=placement(v,c.scene) if self.cam else v
                    self.items.append((v,left-u,cy-z,self.cam and p==v,(tuple(p.delta),p.frame_scale,p.frame_height,p.left_origin)))
                else:self.fixed.append((left,cy,width))
            c.window.cursor_modal_set('SCROLL_XY')
            c.workspace.status_text_set(ui_text('拖至新表面松开 · Esc 取消') if anchor else ui_text('Alt 拖动 · Ctrl 暂停吸附 · Esc 还原'))
            c.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}
    def finish_drag(self,c,restore):
        guides.clear()
        try:
            if restore and self.changed:
                if self.elbow:self.owner.bend=self.bend
                elif not self.anchor:
                    for t,_,_,fresh,state in self.items:
                        p=placement(t,c.scene) if self.cam else t
                        if fresh:
                            for i,q in enumerate(t.positions):
                                if p==q:t.positions.remove(i);break
                        else:p.delta,p.frame_scale,p.frame_height,p.left_origin=state
        except ReferenceError:pass
        c.window.cursor_modal_restore();c.workspace.status_text_set(None);redraw(c)
    def cancel(self,c):self.finish_drag(c,True)
    def modal(self,c,e):
        if c.mode=='EDIT_MESH' or e.type in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'} or not c.scene.cc_show:
            self.cancel(c);return {'CANCELLED'}
        mx,my=e.mouse_region_x,e.mouse_region_y
        if e.type=='LEFTMOUSE' and e.value=='RELEASE':
            if self.anchor and self.changed:
                try:
                    reg,rv=c.region,c.region_data
                    origin=view.region_2d_to_origin_3d(reg,rv,(mx,my))
                    ray=view.region_2d_to_vector_3d(reg,rv,(mx,my))
                    dg=c.evaluated_depsgraph_get()
                    ok,p,_,face,obj,mat=c.scene.ray_cast(dg,origin,ray)
                    if not ok:raise ValueError(ui_text('未命中表面，保留原端点'))
                    t=self.owner
                    local=mat.inverted()@p
                    labelpos=project(reg,rv,p)
                    if labelpos is None:raise ValueError(ui_text('端点不可见'))
                    t.obj=obj;t.local=local;t.face=face;t.material_name=material_at(t,dg)
                    setplace(t,c.scene,self.cam,(self.box[0]-labelpos.x)/self.zoom,(self.box[1]-labelpos.y)/self.zoom,*self.frame)
                except Exception as ex:
                    self.report({'WARNING'},str(ex));self.cancel(c);return {'CANCELLED'}
            self.finish_drag(c,False)
            return {'FINISHED'} if self.changed else {'CANCELLED'}
        if e.type=='MOUSEMOVE':
            dx=mx-self.origin[0];dy=my-self.origin[1]
            if not self.changed and abs(dx)+abs(dy)<2:return {'RUNNING_MODAL'}
            self.changed=True;guides.clear()
            reg=c.region;rid=reg.as_pointer()
            if self.anchor:guides.append((rid,self.box[:2],(mx,my)))
            elif self.elbow:self.owner.bend=(self.bend[0]+self.sign*dx/self.scale,self.bend[1]+dy/self.scale)
            else:
                if self.fixed and c.scene.cc_style.snap and not e.ctrl:
                    l,y,w=self.box
                    ex,gx=min(((u+f*d-l-f*w-dx,u+f*d) for u,v,d in self.fixed for f in (0,.5,1)),key=lambda p:abs(p[0]))
                    ey,gy=min(((v-y-dy,v) for u,v,d in self.fixed),key=lambda p:abs(p[0]))
                    if abs(ex)<=6:dx+=ex;guides.append((rid,(gx,0),(gx,reg.height)))
                    if abs(ey)<=6:dy+=ey;guides.append((rid,(0,gy),(reg.width,gy)))
                for t,x,y,_,_ in self.items:setplace(t,c.scene,self.cam,(x+dx)/self.zoom,(y+dy)/self.zoom,*self.frame)
            c.area.tag_redraw()
        return {'RUNNING_MODAL'}

hover=None
last_hover=0
guides=[]
active=None
def stop(c):
    global active
    active=None
    if c and c.screen:
        c.workspace.status_text_set(None);redraw(c)
header_hook=None
def visibility_update(sc,c):
    if c and c.screen:
        if active and not sc.cc_show:stop(c)
        redraw(c)
def header(self,c):
    if get(c).top:
        row=self.layout.row(align=True)
        row.operator('ccard.toggle',text='',icon='GREASEPENCIL',depress=bool(active))
        row.prop(c.scene,'cc_show',text='',icon='HIDE_OFF' if c.scene.cc_show else 'HIDE_ON',toggle=True)
class HeaderProxy:
    def __init__(self,base,c):
        self.base=base
        self.layout=LayoutProxy(base,c)
    def __getattr__(self,key):return getattr(self.base,key)
class LayoutProxy:
    def __init__(self,base,c):
        self.base=base;self.context=c;self.layout=base.layout
    def __getattr__(self,key):return getattr(self.layout,key)
    def popover(self,*args,**kw):
        if kw.get('panel')=='VIEW3D_PT_object_type_visibility':header(self.base,self.context)
        return self.layout.popover(*args,**kw)
def mount_header():
    global header_hook
    ht=bpy.types.VIEW3D_HT_header
    ht.append(header)
    group=ht.draw._draw_funcs
    for f in list(group):
        nested=getattr(f.__globals__.get('normalheader'),'_draw_funcs',())
        for pool in (group,nested):
            for i,original in enumerate(pool):
                if original.__module__!='bl_ui.space_view3d' or original.__name__!='draw' or 'VIEW3D_PT_object_type_visibility' not in original.__code__.co_consts:continue
                def wrapped(base,c,draw=original):
                    return draw(HeaderProxy(base,c),c)
                pool[i]=wrapped
                header_hook=(pool,original,wrapped)
                ht.remove(header)
                return
def unmount_header():
    global header_hook
    if header_hook:
        pool,original,wrapped=header_hook
        if wrapped in pool:pool[pool.index(wrapped)]=original
        header_hook=None
    else:bpy.types.VIEW3D_HT_header.remove(header)
class CC_OT_toggle(Operator):
    bl_idname='ccard.toggle'
    bl_translation_context='NixxCards'
    bl_label='Color Cards · Continuous labeling'
    bl_description='Drag from a surface and release to place each label. Esc or right-click exits'
    def execute(self,c):
        global active
        if active:stop(c)
        elif c.mode=='EDIT_MESH' or rowid(get(c))<0:
            self.report({'WARNING'},ui_text('请退出网格编辑并选择有效色卡'));return {'CANCELLED'}
        else:
            active=(c.area.as_pointer(),c.scene.session_uid)
            c.scene.cc_show=True
            c.workspace.status_text_set(ui_text('连续标注 · 从表面按住左键拖出 · Esc 或右键退出'));redraw(c)
        return {'FINISHED'}
class CC_OT_watch(Operator):
    bl_idname='ccard.watch'
    bl_translation_context='NixxCards'
    bl_label='Hover and continuous labeling'
    bl_options={'INTERNAL'}
    @classmethod
    def poll(cls,c):return bool(active or (c.scene and c.scene.cc_show and c.scene.cc_tags and c.scene.cc_style.hover and c.mode!='EDIT_MESH'))
    def invoke(self,c,e):
        global hover,last_hover
        if active and (c.mode=='EDIT_MESH' or c.scene.session_uid!=active[1]):stop(c)
        if active and e.type in {'ESC','RIGHTMOUSE'}:stop(c);return {'FINISHED'}
        if c.region.type!='WINDOW' or not c.region_data:return {'PASS_THROUGH'}
        if active and c.area.as_pointer()==active[0] and e.type=='LEFTMOUSE':
            if rowid(get(c))<0:stop(c);return {'PASS_THROUGH'}
            bpy.ops.ccard.mark('INVOKE_DEFAULT',continuous=True,start_x=e.mouse_x,start_y=e.mouse_y);return {'FINISHED'}
        if e.type=='MOUSEMOVE' and not active and CC_OT_drag.poll(c):
            now=monotonic()
            if now-last_hover<.016 and len(c.scene.cc_tags)>50:return {'PASS_THROUGH'}
            last_hover=now
            current=None
            for entry in screen_tags(c,c.region,c.region_data):
                if label_hit(c,entry,e.mouse_region_x,e.mouse_region_y):current=(c.region.as_pointer(),entry[0].as_pointer())
            if current!=hover:hover=current;c.area.tag_redraw()
        return {'PASS_THROUGH'}
class CC_OT_edit(Operator):
    bl_idname='ccard.edit'
    bl_translation_context='NixxCards'
    bl_label='Edit label'
    bl_options={'UNDO'}
    idx:I()
    first:S(translation_context='NixxCards',name='Title')
    second:S(translation_context='NixxCards',name='Description')
    def invoke(self,c,e):
        t=c.scene.cc_tags[self.idx];self.first=display(t);self.second=t.detail
        return c.window_manager.invoke_props_dialog(self)
    def draw(self,c):
        self.layout.prop(self,'first');self.layout.prop(self,'second')
    def execute(self,c):
        t=c.scene.cc_tags[self.idx];key='en_title' if translated_title(t) else 'title'
        if self.first!=display(t):setattr(t,key,self.first)
        t.detail=self.second;redraw(c);return {'FINISHED'}

def knee(t,st,x,y,l,k):
    u,v=t.bend if st.route=='FREE' else (16,0)
    return x+(-u if x==l else u)*k,y+v*k
def leader(t,st,a,b,x,y,l,k):
    if st.smart and st.route=='ELBOW' and abs(x-a)<18*k:return [(a,b),(x,y)]
    return [(a,b)]+([] if st.route=='LINE' else [knee(t,st,x,y,l,k)])+[(x,y)]
def tip(path,k):
    (a,b),(x,y)=path[:2]
    m=math.atan2(y-b,x-a)
    return [(a,b)]+[(a+12*k*math.cos(m+i),b+12*k*math.sin(m+i)) for i in (.38,-.38)]
def ink(st,dark,luma=None):
    if not st.auto:return tuple(st.text)
    if luma is None:luma=.45
    opacity=st.alpha if dark else 0
    luma=luma*(1-opacity)+opacity*sum(a*b for a,b in zip(st.bg,(.213,.715,.072)))
    return (0.,)*3 if luma>.56 else (1.,)*3
def backdrop(st,dark,W,H):
    if not st.auto or (dark and st.alpha==1):return lambda x,y:None
    p=bpy.path.abspath(st.backdrop)
    if not p or not Path(p).is_file():return lambda x,y:None
    from PIL import Image
    with Image.open(p) as im:
        small=im.convert('L').resize((128,128))
    return lambda x,y:small.getpixel((max(0,min(127,int(x/W*128))),max(0,min(127,int((1-y/H)*128)))))/255
def curve(l,b,w,h,r):
    r=max(0,min(w/2,h/2,r))
    if not r:return [(l,b),(l+w,b),(l+w,b+h),(l,b+h)]
    return [(x+r*math.cos(i*math.pi/12),y+r*math.sin(i*math.pi/12)) for j,(x,y) in enumerate(((l+w-r,b+h-r),(l+r,b+h-r),(l+r,b+r),(l+w-r,b+r))) for i in range(j*6,j*6+7)]
preview={}
def draw_items(c):
    if c.scene.cc_show:yield from screen_tags(c,c.region,c.region_data)
    item=preview.get(c.region.as_pointer())
    if item:yield item
def mark_preview(op,c,xy):
    from types import SimpleNamespace
    obj,local,r,prefix,color,image=op.hit
    st=c.scene.cc_style
    reg,rv=op.reg,op.rv
    t=SimpleNamespace(title=prefix+label(r),book=r[0],code=r[1],obj=obj,image_name=image,material_name=op.matname,note='',detail=detail(r).replace(hx(r[4]),hx(color)),number='',rgb=color,chosen=True,bend=(16,0))
    k=st.size/14*st.view_size*factor(c,rv)
    width=width_of(t,st)
    fw,fh=frame_size(c,reg,rv)
    if fh and fw and not c.scene.render.use_multiview and c.scene.camera.data.type in {'PERSP','ORTHO'}:
        w,h,_,_,W,H=dimensions(c.scene)
        k=label_scale(c.scene,w,h,W,H,width)*fh/h
    a,b=op.start
    w=width*k
    x,y,l=safe_box(st,reg.width,reg.height,a,b,xy.x-(w if xy.x<a else 0),xy.y,w,k)
    preview[op.region_id]=(t,(a,b,x,y,l,w),k)
    op.area.tag_redraw()
def draw():
    import gpu,blf
    from gpu_extras.batch import batch_for_shader
    c=bpy.context
    if not c.region_data or not c.scene.cc_show or (not preview and not c.scene.cc_tags):return
    st=c.scene.cc_style
    font=font_id(fontfile(st))
    sh=gpu.shader.from_builtin('SMOOTH_COLOR')
    vertices=[];colors=[];texts=[];thumbnails=[]
    def flush():
        if not vertices:return
        batch=batch_for_shader(sh,'TRIS',{'pos':vertices,'color':colors})
        sh.bind();batch.draw(sh)
        vertices.clear();colors.clear()
    def shape(points,color):
        if not points:return
        vertices.extend([(x,y,0.) for x,y in points])
        colors.extend([color]*len(points))
        if len(vertices)>=24000:flush()
    def poly(p,col):
        shape([v for i in range(2,len(p)) for v in (p[0],p[i-1],p[i])],col)
    def line(path,size,col):
        points=[]
        for (u,v),(p,q) in zip(path,path[1:]):
            length=math.hypot(q-v,p-u)
            if length<.001:continue
            dx=(q-v)*size/(2*length);dy=(u-p)*size/(2*length)
            points.extend(((u-dx,v-dy),(u+dx,v+dy),(p+dx,q+dy),(u-dx,v-dy),(p+dx,q+dy),(p-dx,q-dy)))
        shape(points,col)
    old=gpu.state.blend_get()
    gpu.state.blend_set('ALPHA')
    try:
        for t,(a,b,x,y,l,w),k in draw_items(c):
            tint=tuple(v/255 for v in srgb(t.rgb))+(1,)
            active=t.chosen or (st.hover and hover==(c.region.as_pointer(),t.as_pointer()))
            edge=(1,.62,.1,1) if active else (*st.border,1)
            lum=None
            if st.auto and (not c.scene.cc_dark or st.alpha<1):
                try:
                    buf=gpu.state.active_framebuffer_get().read_color(int(c.region.x+l+w/2),int(c.region.y+y),1,1,3,0,'FLOAT')
                    buf.dimensions=3
                    lum=sum(buf[i]*v for i,v in enumerate((.213,.715,.072)))
                except Exception:pass
            color=ink(st,c.scene.cc_dark,lum)
            path=leader(t,st,a,b,x,y,l,k)

            line(path,st.weight*k,(*st.lead,1))
            if st.end=='ARROW':poly(tip(path,k),(*st.lead,1))
            else:
                circle=curve(a-4*k,b-4*k,8*k,8*k,4*k)
                if st.end=='DOT':poly(circle,tint)
                line(circle+circle[:1],max(1,k),edge)
            border=curve(l,y-23*k,w,46*k,st.radius*k)
            if c.scene.cc_dark:poly(border,(*st.bg,st.alpha))
            line(border+border[:1],max(1,st.thick*k)+(2 if active else 0),edge)
            z=st.chip*k
            chip=curve(l+st.pad*k,y-z/2,z,z,0)
            if showchip(st):poly(chip,tint);line(chip+chip[:1],max(1,k),edge)
            if st.custom and st.field_image and t.image_name:
                picture=bpy.data.images.get(t.image_name)
                if picture:
                    thumbnails.append((picture,l+thumb_left(st)*k,y-z/2,z))
            texts.append((lines(t,st),k,color,l,y))
        flush()
        if thumbnails:
            from gpu_extras.presets import draw_texture_2d
            for picture,xx,yy,zz in thumbnails:
                try:draw_texture_2d(gpu.texture.from_image(picture),(xx,yy),zz,zz)
                except Exception:pass
        for labels,k,color,l,y in texts:
            for txt,dy,size in labels:
                blf.size(font,max(1,round(size*k)))




                blf.position(font,l+tx(st)*k,y+dy*k,0);blf.color(font,*color,1);blf.draw(font,txt)
        for region,p,q in guides:
            if region==c.region.as_pointer():line([p,q],1,(.1,1,1,1))
        flush()
    finally:gpu.state.blend_set(old)

def upstream(slot):
    if not slot or not slot.is_linked:return None,None
    link=slot.links[0]
    for _ in range(32):
        node=link.from_node
        if node.type!='REROUTE':return node,link.from_socket
        if not node.inputs[0].is_linked:return None,None
        link=node.inputs[0].links[0]
    raise ValueError(ui_text('转接节点过多'))

def surface_slot(m):
    if not m or not m.node_tree:return None
    out=next((n for n in m.node_tree.nodes if n.type=='OUTPUT_MATERIAL' and n.is_active_output),None)
    bs,_=upstream(out.inputs.get('Surface') if out else None)
    if bs and bs.type in {'BSDF_PRINCIPLED','BSDF_DIFFUSE'}:return bs.inputs[0]
    if bs and bs.type=='EMISSION':return bs.inputs['Color']
    raise ValueError(ui_text('暂不支持混合着色器和节点组，无法确定表面颜色'))

def hit_uv(mesh,index,p,name):
    from mathutils.geometry import closest_point_on_tri,barycentric_transform
    layer=mesh.uv_layers.get(name) if name else next((l for l in mesh.uv_layers if l.active_render),mesh.uv_layers.active)
    if not layer:raise ValueError(ui_text('未找到贴图使用的 UV 层'))
    if index<0 or index>=len(mesh.polygons):raise ValueError(ui_text('未找到命中面'))
    best=None
    for tri in mesh.loop_triangles:
        if tri.polygon_index!=index:continue
        a,b,d=[mesh.vertices[j].co for j in tri.vertices]
        if (b-a).cross(d-a).length_squared<1e-25:continue
        v=closest_point_on_tri(p,a,b,d)
        dist=(p-v).length_squared
        if best is None or dist<best[0]:
            uv=[Vector((*layer.uv[j].vector,0.0)) for j in tri.loops]
            best=(dist,barycentric_transform(v,a,b,d,*uv))
            if dist<1e-14:break
    if best is None:raise ValueError(ui_text('无法计算该面的 UV'))
    return best[1]

def uv_at(slot,mesh,face,p,depth=0):
    from mathutils import Euler
    if depth>16:raise ValueError(ui_text('贴图坐标连接层级太深'))
    node,out=upstream(slot)
    if not node:return hit_uv(mesh,face,p,'')
    if node.type=='UVMAP' and not node.from_instancer:return hit_uv(mesh,face,p,node.uv_map)
    if node.type=='TEX_COORD' and out.name=='UV' and not node.from_instancer:return hit_uv(mesh,face,p,'')
    if node.type=='MAPPING':
        if not node.inputs[0].is_linked or any(i.is_linked for i in node.inputs[1:]):raise ValueError(ui_text('暂不支持程序化映射参数'))
        v=uv_at(node.inputs[0],mesh,face,p,depth+1)
        loc,rot,sc=[Vector(i.default_value) for i in node.inputs[1:4]]
        R=Euler(tuple(rot),'XYZ').to_matrix()
        if node.vector_type=='TEXTURE':
            if any(abs(k)<1e-12 for k in sc):raise ValueError(ui_text('映射缩放为零'))
            return (R.transposed()@(v-loc))/sc
        if node.vector_type in {'POINT','VECTOR'}:
            v=R@(v*sc)
            return v+loc if node.vector_type=='POINT' else v
    raise ValueError(ui_text('仅支持 UV、UV 贴图和常规映射节点'))

pixcache={}
def pixel(tex,uv):
    im=tex.image
    if not im or im.source not in {'FILE','GENERATED'} or tex.projection!='FLAT':
        raise ValueError(ui_text('请使用普通平面图片贴图，暂不支持 UDIM 或视频'))
    w,h=im.size
    if w*h==0:raise ValueError(ui_text('图片无法读取，请检查贴图路径'))
    px=im.pixels
    channels=len(px)//(w*h)
    if channels not in (3,4):raise ValueError(ui_text('图片通道格式不支持'))
    space=im.colorspace_settings.name
    if space not in {'sRGB','Linear Rec.709','Linear','Non-Color','Raw'}:
        raise ValueError(ui_text('暂不支持此图片色彩空间：')+space)
    def bound(i,n):
        if tex.extension=='REPEAT':return i%n
        if tex.extension=='MIRROR':
            j=i%(2*n)
            return j if j<n else 2*n-j-1
        if tex.extension=='CLIP' and not 0<=i<n:return None
        return min(n-1,max(i,0))
    def read(i,j):
        i=bound(i,w);j=bound(j,h)
        if i is None or j is None:return Vector((0,0,0,0))
        a=(j*w+i)*channels
        key=(im.session_uid,im.filepath,w,h,a,channels)
        now=monotonic()
        last,raw=pixcache.get(key,(0,None))
        if im.is_dirty or now-last>.6:
            raw=tuple(px[a:a+channels])
            if len(pixcache)>4096:pixcache.clear()
            pixcache[key]=(now,raw)
        rgb=raw[:3]
        if not im.is_float and space=='sRGB':rgb=linear(rgb)
        alpha=raw[3] if channels==4 and im.alpha_mode not in {'NONE','CHANNEL_PACKED'} else 1.
        return Vector((*rgb,alpha))
    u,v=uv.x*w,uv.y*h
    sample_key=(im.session_uid,im.filepath,w,h,space,im.alpha_mode,tex.extension,tex.interpolation,u,v)
    if not im.is_dirty:
        last,result=texture_samples.get(sample_key,(0,None))
        if result and monotonic()-last<.6:return result
    if tex.interpolation=='Closest':col=read(math.floor(u),math.floor(v))
    else:
        u-=.5;v-=.5
        i,j=math.floor(u),math.floor(v)
        col=read(i,j).lerp(read(i+1,j),u-i).lerp(read(i,j+1).lerp(read(i+1,j+1),u-i),v-j)
    if col[3]<.001:raise ValueError(ui_text('此处为透明像素，请点图案内侧'))
    if len(texture_samples)>1024:texture_samples.clear()
    texture_samples[sample_key]=(monotonic(),tuple(col[:3]))
    return tuple(col[:3])
texture_samples={}
def hit_color(obj,dg,face,local):
    ob=obj.evaluated_get(dg);mesh=ob.data
    if ob.type!='MESH' or not 0<=face<len(mesh.polygons):raise ValueError(ui_text('请点击网格表面'))
    idx=mesh.polygons[face].material_index
    if idx>=len(ob.material_slots):raise ValueError(ui_text('命中面没有材质'))
    m=ob.material_slots[idx].material
    if not m:raise ValueError(ui_text('材质槽为空'))
    slot=surface_slot(m)
    if not slot:return tuple(m.diffuse_color[:3]),''
    node,out=upstream(slot)
    if not node:return tuple(slot.default_value[:3]),''
    if node.type=='RGB':return tuple(out.default_value[:3]),''
    if node.type!='TEX_IMAGE' or out.name!='Color':raise ValueError(ui_text('贴图经过调色或混合，无法直接提取基础色'))
    uv=uv_at(node.inputs['Vector'],mesh,face,local)
    return pixel(node,uv),node.image.name

class CC_OT_mark(Operator):
    bl_idname='ccard.mark'
    bl_translation_context='NixxCards'
    bl_label='Add color label'
    bl_description='Drag from the surface and release to place. Right-click cancels'
    bl_options={'UNDO'}
    start_x:I(options={'HIDDEN','SKIP_SAVE'})
    start_y:I(options={'HIDDEN','SKIP_SAVE'})
    continuous:B(default=False,options={'SKIP_SAVE'})
    def invoke(self,c,event):
        self.area=c.area
        self.reg=next(r for r in c.area.regions if r.type=='WINDOW')
        self.rv=c.space_data.region_3d
        self.region_id=self.reg.as_pointer()
        c.scene.cc_show=True
        self.hit=None
        if c.mode=='EDIT_MESH':return {'CANCELLED'}
        if self.continuous:
            from types import SimpleNamespace
            res=self.modal(c,SimpleNamespace(type='LEFTMOUSE',value='PRESS',mouse_x=self.start_x,mouse_y=self.start_y))
            if res!={'RUNNING_MODAL'}:return res
        if not self.continuous:c.workspace.status_text_set(ui_text('按住左键从表面拖出标注，松开完成 · Esc 取消'))
        c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    def cancel(self,c):
        preview.pop(self.region_id,None)
        c.workspace.status_text_set(ui_text('连续标注 · 按住左键拖出 · Esc 退出') if self.continuous and active else None)
        redraw(c)
    def modal(self,c,e):
        if c.mode=='EDIT_MESH' or e.type in {'RIGHTMOUSE','ESC','WINDOW_DEACTIVATE'} or (self.continuous and not active):
            if self.continuous:stop(c)
            self.cancel(c);return {'CANCELLED'}
        reg=self.reg;rv=self.rv
        xy=Vector((e.mouse_x-reg.x,e.mouse_y-reg.y))
        if self.hit and e.type=='MOUSEMOVE':
            mark_preview(self,c,xy)
            return {'RUNNING_MODAL'}
        if e.type!='LEFTMOUSE' or e.value!=('RELEASE' if self.hit else 'PRESS'):return {'RUNNING_MODAL'}
        if not (0<xy.x<reg.width and 0<xy.y<reg.height) or any(r.type in {'HEADER','UI','TOOL_HEADER','TOOLS'} and r.x<=e.mouse_x<r.x+r.width and r.y<=e.mouse_y<r.y+r.height for r in self.area.regions):
            self.cancel(c);return {'CANCELLED'}
        if self.hit:
            self.cancel(c)
            if (xy-self.start).length<4:return {'CANCELLED'}
        try:
            if not self.hit:
                origin=view.region_2d_to_origin_3d(reg,rv,xy)
                ray=view.region_2d_to_vector_3d(reg,rv,xy)
                dg=c.evaluated_depsgraph_get()
                ok,p,_,face,obj,mat=c.scene.ray_cast(dg,origin,ray)
                if not ok:
                    self.cancel(c);self.report({'INFO'},ui_text('请从模型表面开始拖动'));return {'CANCELLED'}
                s=get(c);r=records[rowid(s)];prefix=''
                local=mat.inverted()@p
                color=r[4];image=''
                if s.material:
                    color,image=hit_color(obj,dg,face,local)
                    r=records[results(s.book,hx(color))[0]]
                    if hx(r[4])!=hx(color):prefix='≈ '
                self.matname=''
                if obj.type=='MESH':
                    ob=obj.evaluated_get(dg)
                    if 0<=face<len(ob.data.polygons):
                        idx=ob.data.polygons[face].material_index
                        if idx<len(ob.material_slots) and ob.material_slots[idx].material:self.matname=ob.material_slots[idx].material.name
                self.was_material=s.material;self.face=face;self.hit=(obj,local,r,prefix,color,image)
                self.start=xy.copy()
                c.workspace.status_text_set(ui_text('拖动到标注位置 · 松开左键完成 · Esc 取消'))
                return {'RUNNING_MODAL'}
            obj,local,r,prefix,color,image=self.hit
            pos=project(reg,rv,obj.matrix_world@local)
            if pos is None:raise ValueError(ui_text('标注点不在当前视图'))
            t=c.scene.cc_tags.add()
            t.obj=obj;t.local=local;t.delta=(xy-pos)/factor(c,rv);t.title=prefix+label(r);t.rgb=color
            if camera_mode(c) and c.scene.cc_style.separate and c.scene.cc_style.only:t.only_cam=c.scene.camera
            t.face=self.face;t.follow=self.was_material;t.book=r[0];t.code=r[1]
            t.material_name=self.matname
            t.image_name=image;t.match_hex=hx(r[4])
            t.detail='  '.join(v for v in [('P.'+r[3]) if r[3] else '',hx(color)] if v)
            t.frame_scale,t.frame_height=frame_size(c,reg,rv)
            c.scene.cc_show=True;remember(lookup.get(r[:2],-1))
            redraw(c);c.workspace.status_text_set(ui_text('连续标注 · 从表面按住左键拖出 · Esc 退出') if self.continuous else None)
            return {'FINISHED'}
        except Exception as exc:
            c.workspace.status_text_set(None);self.report({'WARNING'},str(exc));return {'CANCELLED'}
from bpy_extras.io_utils import ExportHelper as bpy_extras_export
def dimensions(scene):
    r=scene.render
    w=max(1,r.resolution_x*r.resolution_percentage//100)
    h=max(1,r.resolution_y*r.resolution_percentage//100)
    if r.use_border and r.use_crop_to_border:
        x,y=int(w*r.border_min_x),int(h*r.border_min_y)
        return w,h,x,y,int(w*r.border_max_x)-x,int(h*r.border_max_y)-y
    return w,h,0,0,w,h

def render_tags(c,issues=None):
    scene=c.scene
    r=scene.render
    if not scene.camera:raise ValueError(ui_text('请先设置场景的渲染相机'))
    dg=c.evaluated_depsgraph_get()
    cam=scene.camera.evaluated_get(dg)
    if cam.type!='CAMERA' or cam.data.type not in {'PERSP','ORTHO'} or r.use_multiview:
        raise ValueError(ui_text('请使用单视图透视或正交相机'))
    w,h,ox,oy,W,H=dimensions(scene)
    if min(W,H)<1:raise ValueError(ui_text('渲染裁切区域过小'))
    viewmat=cam.matrix_world.normalized().inverted()
    projection=cam.calc_matrix_camera(dg,x=w,y=h,scale_x=r.pixel_aspect_x,scale_y=r.pixel_aspect_y)
    tags=[]
    for t in scene.cc_tags:
        if not t.enabled or not valid(t,scene) or t.obj.hide_render or not visible_cam(t,scene):continue
        place=placement(t,scene)
        ob=t.obj.evaluated_get(dg)
        world=ob.matrix_world@Vector(t.local)
        camera=viewmat@world
        if issues is not None:issues.append(title(t)+ui_text(' · 锚点在成图外'))
        if not cam.data.clip_start<=-camera.z<=cam.data.clip_end:continue
        q=projection@camera.to_4d()
        if q.w<=0:continue
        a=(q.x/q.w+1)*w*.5-ox
        b=(q.y/q.w+1)*h*.5-oy
        if not (0<=a<=W and 0<=b<=H):continue
        if r.use_border and not r.use_crop_to_border:
            if not (r.border_min_x*w<=a<=r.border_max_x*w and r.border_min_y*h<=b<=r.border_max_y*h):continue
        width=width_of(t,scene.cc_style)
        margin=min(W,H)*scene.cc_style.margin/100
        k=label_scale(scene,w,h,W,H,width)
        dx,dy=place.delta
        if place.frame_scale>0:
            dx*=w/place.frame_scale
            dy*=h/max(1,place.frame_height)
        else:
            dx*=k;dy*=k
        left=a+dx-(width*k if dx<0 and not place.left_origin else 0)
        if issues is not None:
            issues.pop()
            if left<margin+3*k or left+(width+3)*k>W-margin or not margin+28*k<=b+dy<=H-margin-28*k:issues.append(title(t)+ui_text(' · 标签越界，已自动内移'))
            if scene.cc_style.route=='FREE' and not (0<=b+dy+t.bend[1]*k<=H and 0<=left-t.bend[0]*k<=W if a<left+width*k/2 else 0<=b+dy+t.bend[1]*k<=H and 0<=left+(width+t.bend[0])*k<=W):issues.append(title(t)+ui_text(' · 折点越界'))
        xx,yy,left=safe_box(scene.cc_style,W,H,a,b,left,b+dy,width*k,k)
        tags.append((t,(a,b,xx,yy,left,width*k),k))
    return W,H,tags

def frame_size(c,reg,rv):
    cam=c.scene.camera
    if rv.view_perspective!='CAMERA' or not cam or c.space_data.camera!=cam:return (0,0)
    corners=[project(reg,rv,cam.matrix_world.normalized()@pt) for pt in cam.data.view_frame(scene=c.scene)]
    if any(p is None for p in corners):return (0,0)
    return tuple(max(p[i] for p in corners)-min(p[i] for p in corners) for i in range(2))

def css(rgb):
    return '#%02X%02X%02X'%tuple(round(255*v) for v in rgb)


import io,base64
@lru_cache(96)
def thumbdata(path,mtime,packed):
    from PIL import Image,ImageOps
    with Image.open(io.BytesIO(packed) if packed else path) as im:
        im.draft('RGB',(128,128))
        im.thumbnail((200,200))
        tile=ImageOps.fit(im.convert('RGBA'),(128,128))
        buf=io.BytesIO();tile.save(buf,'PNG')
        return buf.getvalue()
def thumb(t,st):
    if not st.custom or not st.field_image or not t.image_name:return
    im=bpy.data.images.get(t.image_name)
    if not im:return
    try:
        if im.packed_file:
            if im.packed_file.size>32000000:return
            return thumbdata(im.name,0,im.packed_file.data)
        p=bpy.path.abspath(im.filepath,library=im.library)
        return thumbdata(p,os.stat(p).st_mtime_ns,None)
    except Exception:return
def thumb_left(st):return st.pad+(st.chip+st.pad if showchip(st) else 0)
def svg_text(W,H,tags,dark=True):
    st=bpy.context.scene.cc_style
    family={'msyh.ttc':'Microsoft YaHei','msyhbd.ttc':'Microsoft YaHei','simsun.ttc':'SimSun','simhei.ttf':'SimHei'}.get(st.font,Path(st.path).stem)
    try:
        from PIL import ImageFont
        family=ImageFont.truetype(fontfile(st),14).getname()[0]
    except Exception:pass
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}px" height="{H}px" viewBox="0 0 {W} {H}" font-family="{escape(family, {chr(34):"&quot;"})}, sans-serif" font-weight="{700 if st.font=="msyhbd.ttc" else 400}">']
    sample=backdrop(st,dark,W,H)
    for t,coords,k in tags:
        color=ink(st,dark,sample(coords[4]+coords[5]/2,coords[3]))
        a,b,x,y,left,width=coords
        a,b,x,y,left,width=a/k,(H-b)/k,x/k,(H-y)/k,left/k,width/k
        path=leader(t,st,a,b,x,y,left,k=1)
        path=[(u,2*y-v) if i==1 and len(path)==3 else (u,v) for i,(u,v) in enumerate(path)]
        pts=lambda ps:' '.join(f'{u},{v}' for u,v in ps)
        out.append(f'<g transform="scale({k})"><title>{escape(title(t))} {hx(t.rgb)}</title>')

        out.append(f'<polyline points="{pts(path)}" fill="none" stroke="{css(st.lead)}" stroke-width="{st.weight}"/>')
        if st.end=='ARROW':out.append(f'<polygon points="{pts(tip(path,1))}" fill="{css(st.lead)}"/>')
        else:out.append(f'<circle cx="{a}" cy="{b}" r="4" fill="{hx(t.rgb) if st.end=="DOT" else "none"}" stroke="{css(st.border)}"/>')
        out.append(f'<rect x="{left}" y="{y-23}" width="{width}" height="46" rx="{st.radius}" fill="{css(st.bg) if dark else "none"}" fill-opacity="{st.alpha}" stroke="{css(st.border)}" stroke-width="{st.thick}"/>')
        blob=thumb(t,st)
        if blob:
            encoded=base64.b64encode(blob).decode()
            out.append(f'<image x="{left+thumb_left(st)}" y="{y-st.chip/2}" width="{st.chip}" height="{st.chip}" href="data:image/png;base64,{encoded}"/>')
        if showchip(st):out.append(f'<rect x="{left+st.pad}" y="{y-st.chip/2}" width="{st.chip}" height="{st.chip}" fill="{hx(t.rgb)}" stroke="{css(st.border)}"/>')
        for line,dy,sz in lines(t,st):

            out.append(f'<text x="{left+tx(st)}" y="{y-dy}" font-size="{sz}" fill="{css(color)}">{escape(line)}</text>')
        out.append('</g>')
    return '\n'.join(out+['</svg>'])

def write_pdf(path,c,W,H,tags):
    import sys
    vendor=str(ROOT/'vendor')
    sys.path.insert(0,vendor)
    try:
        from reportlab.pdfgen import canvas
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.lib.utils import ImageReader
    finally:sys.path.remove(vendor)
    st=c.scene.cc_style;dark=c.scene.cc_dark
    fp=fontfile(st)
    face='Nixx'+str(abs(hash(fp)))
    if face not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(face,fp))
    pdf=canvas.Canvas(str(path),pagesize=(W,H),pageCompression=1)
    sample=backdrop(st,dark,W,H)
    for t,(a,b,x,y,l,w),k in tags:
        inkcolor=ink(st,dark,sample(l+w/2,y))
        pdf.saveState();pdf.scale(k,k)
        a,b,x,y,l,w=[v/k for v in (a,b,x,y,l,w)]
        points=leader(t,st,a,b,x,y,l,1)
        def poly(points,solid=False):
            p=pdf.beginPath();p.moveTo(*points[0])
            for pt in points[1:]:p.lineTo(*pt)
            if solid:p.close()
            pdf.drawPath(p,stroke=int(not solid),fill=int(solid))

        pdf.setStrokeColorRGB(*st.lead);pdf.setLineWidth(st.weight);poly(points)
        pdf.setFillColorRGB(*st.lead)
        pdf.setStrokeColorRGB(*st.border);pdf.setLineWidth(1)
        tint=tuple(i/255 for i in srgb(t.rgb))
        if st.end=='ARROW':poly(tip(points,1),True)
        else:
            pdf.setFillColorRGB(*tint);pdf.circle(a,b,4,stroke=1,fill=int(st.end=='DOT'))
        pdf.setLineWidth(st.thick);pdf.setFillColorRGB(*st.bg);pdf.setFillAlpha(st.alpha)
        pdf.roundRect(l,y-23,w,46,st.radius,stroke=1,fill=int(dark));pdf.setFillAlpha(1)
        pdf.setLineWidth(1);pdf.setFillColorRGB(*tint)
        if showchip(st):pdf.rect(l+st.pad,y-st.chip/2,st.chip,st.chip,fill=1)
        blob=thumb(t,st)
        if blob:pdf.drawImage(ImageReader(io.BytesIO(blob)),l+thumb_left(st),y-st.chip/2,st.chip,st.chip,mask='auto')
        pdf.setFillColorRGB(*inkcolor)

        for text,dy,size in lines(t,st):
            pdf.setFont(face,size)
            pdf.drawString(l+tx(st),y+dy,text)
        pdf.restoreState()
    pdf.showPage();pdf.save()
def write_png(path,c,W,H,tags):
    destination=path
    from PIL import Image,ImageDraw,ImageFont
    st=c.scene.cc_style
    fp=fontfile(st)
    if not fp:raise ValueError(ui_text('在标注样式里指定可用的中文字体'))
    scale=2 if W*H<=10000000 else 1
    img=Image.new('RGBA',(W*scale,H*scale))
    draw=ImageDraw.Draw(img)
    sample=backdrop(st,c.scene.cc_dark,W,H)
    for t,(a,b,x,y,l,w),k in tags:
        color=ink(st,c.scene.cc_dark,sample(l+w/2,y))
        path=[(u*scale,(H-v)*scale) for u,v in leader(t,st,a,b,x,y,l,k)]
        a,b=path[0];l*=scale;y=(H-y)*scale;w*=scale;k*=scale

        draw.line(path,fill=css(st.lead),width=max(1,round(k*st.weight)),joint='curve')
        if st.end=='ARROW':draw.polygon(tip(path,k),fill=css(st.lead))
        else:draw.ellipse((a-4*k,b-4*k,a+4*k,b+4*k),fill=hx(t.rgb) if st.end=='DOT' else None,outline=css(st.border),width=max(1,round(k)))
        draw.rounded_rectangle((l,y-23*k,l+w,y+23*k),radius=st.radius*k,fill=css(st.bg)+'%02X'%round(st.alpha*255) if c.scene.cc_dark and st.alpha else None,outline=css(st.border),width=max(1,round(k*st.thick)))
        q=l+st.pad*k;z=st.chip*k
        blob=thumb(t,st)
        if blob:
            sz=max(1,round(z))
            img.alpha_composite(Image.open(io.BytesIO(blob)).resize((sz,sz)),(round(l+thumb_left(st)*k),round(y-z/2)))
        if showchip(st):draw.rectangle((q,y-z/2,q+z,y+z/2),fill=hx(t.rgb),outline=css(st.border),width=max(1,round(k)))
        for line,dy,sz in lines(t,st):
            font=ImageFont.truetype(fp,max(1,round(k*sz)))
            draw.text((l+tx(st)*k,y-dy*k),line,font=font,anchor='ls',fill=css(color))
    if scale>1:img=img.resize((W,H),Image.Resampling.LANCZOS)
    img.save(destination,format='PNG')

def table(c):
    sc=c.scene
    scope=sc.cc_style.scope
    tags=[t for t,v,k in render_tags(c)[2]] if scope=='CAM' else [t for t in sc.cc_tags if t.obj and t.enabled]
    rows={}
    def add(code,detail,color,material,ob,src):
        key=(code,detail,color,material,src)
        rows.setdefault(key,set()).add(ob)
    for t in tags:
        add(title(t),description(t),hx(t.rgb),t.material_name or t.image_name,t.obj.name,out_text('图片采样') if t.image_name else out_text('标注'))
    if scope=='SCENE':
        seen=set()
        for ob in sc.objects:
            if ob.type not in {'MESH','CURVE','FONT','SURFACE'} or ob.hide_render:continue
            for slot in ob.material_slots:
                m=slot.material
                if not m or (ob.name,m.name) in seen:continue
                seen.add((ob.name,m.name))
                try:
                    sock=surface_slot(m)
                    node,out=upstream(sock)
                    if node and node.type=='TEX_IMAGE':
                        add('',node.image.name if node.image else out_text('缺少图片'),'',m.name,ob.name,out_text('贴图 · 依采样点'));continue
                    if node and node.type!='RGB':raise ValueError()
                    col=hx(out.default_value if node else sock.default_value if sock else m.diffuse_color)
                    code=m.get('色卡编号','') if m.get('色卡HEX')==col else ''
                    add(code,'',col,m.name,ob.name,out_text('材质基础色'))
                except Exception:add('','','',m.name,ob.name,out_text('需手动采样'))
    return [[code,detail,color,mat,source,'、'.join(sorted(objects)),len(objects)] for (code,detail,color,mat,source),objects in rows.items()]

def material_at(t,dg):
    ob=t.obj.evaluated_get(dg)
    if ob.type=='MESH' and 0<=t.face<len(ob.data.polygons):
        idx=ob.data.polygons[t.face].material_index
        if idx<len(ob.material_slots) and ob.material_slots[idx].material:return ob.material_slots[idx].material.name
    return ''
def tracked(t,dg):
    if t.face>=0:return hit_color(t.obj,dg,t.face,Vector(t.local))
    return readcolor(bpy.data.materials.get(t.material_name)),''
checks={}
def pending(c):
    key=c.scene.session_uid
    then,rows=checks.get(key,(-1,[]))
    if monotonic()-then>1:
        rows=list(changes(c))
        checks[key]=(monotonic(),rows)
    return rows
def changes(c):
    dg=c.evaluated_depsgraph_get()
    for i,t in enumerate(c.scene.cc_tags):
        if not t.enabled or not t.follow or not valid(t,c.scene):continue
        try:
            color,image=tracked(t,dg)
            if hx(color)!=hx(t.rgb):yield i,color,image
        except Exception:yield i,None,''
def snapshot(p,keys=None):
    data={}
    for prop in p.bl_rna.properties:
        key=prop.identifier
        if key=='rna_type' or (keys and key not in keys):continue
        v=getattr(p,key)
        if prop.type=='COLLECTION':data[key]=[snapshot(q) for q in v]
        elif prop.type=='POINTER':data[key]=v.name if v else ''
        elif getattr(prop,'is_array',False):data[key]=list(v)
        else:data[key]=v
    return data
def assign(p,data):
    for key,v in data.items():
        prop=p.bl_rna.properties.get(key)
        if not prop or key=='rna_type':continue
        if prop.type=='COLLECTION':
            for row in v:assign(getattr(p,key).add(),row)
        elif prop.type=='POINTER':
            if v and v not in bpy.data.objects:raise ValueError(ui_text('缺少对象 ')+v)
            setattr(p,key,bpy.data.objects.get(v))
        else:setattr(p,key,v)
def savebackup(sc,path):
    data=dict(format='Nixx2',tags=[snapshot(t) for t in sc.cc_tags],style=snapshot(sc.cc_style),size=sc.cc_size,dark=sc.cc_dark,show=sc.cc_show)
    Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
def restorebackup(sc,path):
    global restoring
    restoring=True
    try:_restore(sc,path)
    finally:restoring=False
def _restore(sc,path):
    data=json.loads(Path(path).read_text('utf8'))
    if data.get('format')!='Nixx2':raise ValueError(ui_text('备份格式错误'))
    n=len(sc.cc_tags)
    old=snapshot(sc.cc_style);state=sc.cc_size,sc.cc_dark,sc.cc_show
    try:
        for row in data['tags']:assign(sc.cc_tags.add(),row)
        assign(sc.cc_style,data['style'])
        sc.cc_size=data['size'];sc.cc_dark=data['dark'];sc.cc_show=data['show']
    except Exception:
        while len(sc.cc_tags)>n:sc.cc_tags.remove(n)
        assign(sc.cc_style,old);sc.cc_size,sc.cc_dark,sc.cc_show=state
        raise
    for _ in range(n):sc.cc_tags.remove(0)
def excel(path,rows):
    from . import xlsxwriter
    with xlsxwriter.Workbook(path,{'strings_to_formulas':False,'strings_to_urls':False}) as book:
        sheet=book.add_worksheet(out_text('材料表'))
        head=book.add_format({'bold':True,'font_color':'white','bg_color':'#204052','valign':'vcenter'})
        sheet.freeze_panes(1,2)
        sheet.write_row(0,0,[out_text('色样'),out_text('编号'),out_text('品牌 / 色库'),out_text('色号'),out_text('中文名'),out_text('页码'),'HEX',out_text('材质或图片'),out_text('对象'),out_text('标签'),out_text('说明'),out_text('来源'),out_text('对象数')],head)
        for i,w in enumerate([11,10,24,18,22,9,12,28,32,34,40,18,10]):sheet.set_column(i,i,w)
        sheet.set_row(0,26)
        palette={}
        for i,(name,desc,h,mat,src,obs,num) in enumerate(rows,1):
            no,_,txt=name.partition('  ')
            if not no.startswith('A') or not no[1:].isdigit():no='';txt=name
            tag=next((t for t in bpy.context.scene.cc_tags if title(t)==name and hx(t.rgb)==h),None)
            if tag:no=tag.number;txt=display(tag)
            key=(tag.book,tag.code) if tag and tag.book else next((r[:2] for r in records if txt and txt.removeprefix('≈ ') in (label(r),r[0]+' '+r[1])),('',''))
            r=records[lookup[key]] if key in lookup else None
            if h:
                if h not in palette:palette[h]=book.add_format({'bg_color':h})
                sheet.write_blank(i,0,None,palette[h])
            sheet.set_row(i,23)
            sheet.write_row(i,1,[no,'NIPPON' if key[0]=='NIPPON_QTC' and english_labels() else key[0],key[1],card_name(r,english_labels()) if r else '',r[3] if r else '',h,mat,obs,txt,desc,src,num])
        sheet.autofilter(0,0,len(rows),12)
def batch(c,folder):
    import datetime
    sc=c.scene;original=sc.camera
    cams=[o for o in sc.objects if o.type=='CAMERA']
    if not cams:raise ValueError(ui_text('没有相机'))
    folder=Path(folder)/datetime.datetime.now().strftime(ui_text('色卡标注_%Y%m%d_%H%M%S_%f'))
    folder.mkdir(parents=True)
    log=[];done=0
    try:
        for i,cam in enumerate(cams):
            try:
                sc.camera=cam;c.view_layer.update()
                issues=[];w,h,tags=render_tags(c,issues)
                path=folder/(f'{i+1:03}_'+bpy.path.clean_name(cam.name))
                Path(str(path)+'.svg').write_text(svg_text(w,h,tags,sc.cc_dark),encoding='utf8')
                write_png(str(path)+'.png',c,w,h,tags)
                log.append((f'{cam.name} · {len(tags)} labels ' if english_ui() else f'{cam.name} · {len(tags)} 条 ')+' '.join(issues));done+=1
            except Exception as ex:log.append(cam.name+' · '+str(ex))
    finally:sc.camera=original;c.view_layer.update()
    (folder/ui_text('导出检查.txt')).write_text(chr(10).join(log),encoding='utf8')
    return done,len(cams)
class CC_OT_restore(Operator,ImportHelper):
    bl_idname='ccard.restore'
    bl_translation_context='NixxCards'
    bl_label='Restore and replace current labels'
    bl_options={'UNDO'}
    filename_ext='.json'
    filter_glob:S(default='*.json',options={'HIDDEN'})
    def execute(self,c):
        try:
            import time
            path=config().with_name(f'nixx_before_{time.time_ns()}.json')
            savebackup(c.scene,path)
            restorebackup(c.scene,self.filepath);migrate(c.scene);redraw(c)
            self.report({'INFO'},ui_text('已恢复，原标注已备份至 ')+str(path));return {'FINISHED'}
        except Exception as ex:self.report({'ERROR'},str(ex));return {'CANCELLED'}
class CC_OT_output(Operator,bpy_extras_export):
    bl_idname='ccard.output'
    bl_translation_context='NixxCards'
    bl_label='Export'
    kind:E(items=[('PDF','PDF',''),('JSON','Backup',''),('XLSX','Excel',''),('BATCH','Batch',''),('PNG','Transparent PNG',''),('HTML','Swatch Sheet',''),('CSV','Color Details','')],options={'HIDDEN','SKIP_SAVE'})
    filename_ext=''
    def invoke(self,c,e):
        self.filepath=bpy.path.abspath('//')+{'PDF':'Labels','JSON':ui_text('标注备份'),'BATCH':ui_text('批量导出'),'XLSX':ui_text('材料表'),'PNG':ui_text('相机标注'),'HTML':ui_text('色卡表'),'CSV':ui_text('色卡明细')}[self.kind]+'.'+self.kind.lower()
        self.filepath=str(Path(bpy.path.abspath('//'))/Path(self.filepath).name)
        c.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}
    def execute(self,c):
        try:
            path=bpy.path.ensure_ext(self.filepath,'.'+self.kind.lower())
            if self.kind=='JSON':savebackup(c.scene,path)
            elif self.kind=='BATCH':
                count,total=batch(c,Path(path).parent)
                self.report({'INFO'} if count==total else {'WARNING'},(f'Exported {count}/{total} cameras. See the export log in the selected directory' if english_ui() else f'已导出 {count}/{total} 台相机，详见所选目录下的导出检查'))
            elif self.kind=='PDF':
                w,h,tags=render_tags(c)
                if not tags:raise ValueError(ui_text('相机内没有启用的标注'))
                write_pdf(path,c,w,h,tags)
            elif self.kind=='PNG':
                w,h,items=render_tags(c)
                if not items:raise ValueError(ui_text('相机内没有启用的标注'))
                write_png(path,c,w,h,items)
                self.report({'INFO'},(f'Exported transparent labels {w} × {h}' if english_ui() else f'已导出透明标注 {w} × {h}'))
            else:
                rows=table(c)
                if not rows:raise ValueError(ui_text('当前范围没有可导出的记录'))
                header=[out_text('色号 / 标签'),out_text('说明'),'HEX',out_text('材质或图片'),out_text('取色来源'),out_text('对象'),out_text('对象数')]
                if self.kind=='XLSX':excel(path,rows)
                elif self.kind=='CSV':
                    with open(path,'w',encoding='utf-8-sig',newline='') as f:
                        out=csv.writer(f);out.writerow(header)
                        for row in rows:out.writerow([("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for v in row])
                else:
                    html=[out_text('<!doctype html><meta charset="utf-8"><title>色卡表</title><style>body{font:14px system-ui;margin:4%;color:#25313b}table{width:100%;border-collapse:collapse}td,th{padding:9px;border-bottom:1px solid #dde2e6;text-align:left;overflow-wrap:anywhere}th{background:#204052;color:white}i{display:block;width:68px;height:44px;border:1px solid #ddd}tr{break-inside:avoid}*{print-color-adjust:exact}</style>'),(f'<h1>{escape(c.scene.name)} · Color Schedule</h1><p>{len(rows)} records / sRGB / ≈ indicates the closest match</p><table><tr><th>Swatch</th>' if english_labels() else f'<h1>{escape(c.scene.name)} · 色卡表</h1><p>{len(rows)} 条记录　/　sRGB　/　≈ 表示近似色号</p><table><tr><th>色样</th>')+''.join('<th>'+v+'</th>' for v in header)+'</tr>']
                    for row in rows:
                        chip=f'<i style="background:{row[2]}"></i>' if row[2] else '—'
                        html.append('<tr><td>'+chip+'</td>'+''.join('<td>'+escape(str(v))+'</td>' for v in row)+'</tr>')
                    Path(path).write_text(''.join(html)+'</table>',encoding='utf8')
                self.report({'INFO'},(f'Exported {len(rows)} records' if english_ui() else f'已导出 {len(rows)} 条记录'))
            return {'FINISHED'}
        except Exception as ex:self.report({'ERROR'},str(ex));return {'CANCELLED'}


class CC_OT_svg(Operator,bpy_extras_export):
    bl_idname='ccard.svg'
    bl_translation_context='NixxCards'
    bl_label='Export transparent SVG'
    bl_description='Export at camera render size. Align the overlay at the top left'
    filename_ext='.svg'
    filter_glob:S(default='*.svg',options={'HIDDEN'})
    viewport:B(default=False,options={'HIDDEN','SKIP_SAVE'})
    def execute(self,c):
        try:
            if self.viewport:
                reg=next(r for r in c.area.regions if r.type=='WINDOW')
                W,H=reg.width,reg.height
                tags=list(screen_tags(c,reg,c.space_data.region_3d))
            else:W,H,tags=render_tags(c)
            if not tags:raise ValueError(ui_text('画面内没有启用的标注，请检查相机和标注位置'))
            Path(self.filepath).write_text(svg_text(W,H,tags,c.scene.cc_dark),encoding='utf8')
            self.report({'INFO'},(f'{W} × {H} pixels, exported {len(tags)} labels' if english_ui() else f'{W} × {H} 像素，已导出 {len(tags)} 条标注'))
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'},str(e))
            return {'CANCELLED'}

stylekeys='font path size weight text lead bg border thick radius alpha chip pad spacing route end auto gap'.split()
presets={'建筑施工图':((.08,)*3,(1,)*3,0,'LINE','ARROW',False),'室内设计':((.18,.13,.1),(.96,.92,.84),7,'ELBOW','DOT',True),'极简白色':((1,)*3,(0,)*3,0,'LINE','RING',False),'极简黑色':((0,)*3,(1,)*3,0,'LINE','RING',False),'展览展示':((1,)*3,(.04,.09,.16),12,'ELBOW','DOT',True)}
def valid(t,sc):return bool(t.obj and sc.objects.get(t.obj.name)==t.obj)
from bpy.app.handlers import persistent
import tempfile,datetime,hashlib
last_message={}
saved={}
def stamp():return datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
def backup_dir(sc):
    project=bpy.data.filepath or 'unsaved'
    return config().parent/'NixxBackups'/hashlib.sha256((project+sc.name).encode()).hexdigest()[:16]
def backup(sc):
    if not sc.cc_style.autosave or not sc.cc_tags or sc.library:return
    p=backup_dir(sc)
    data=[snapshot(t) for t in sc.cc_tags]
    signature=hash(repr((data,snapshot(sc.cc_style),sc.cc_size,sc.cc_dark)))
    if saved.get(str(p))==signature:return
    p.mkdir(parents=True,exist_ok=True)
    savebackup(sc,p/('labels_'+stamp()+'.json'))
    saved[str(p)]=signature
    for f in sorted(p.glob('labels_*.json'))[:-20]:f.unlink()
def periodic():
    if not bpy.app.is_job_running('RENDER'):
        for sc in bpy.data.scenes:
            try:backup(sc)
            except Exception as ex:last_message[sc.name]=str(ex)
    return 60
def folder_for(sc):
    st=sc.cc_style
    if st.output_dir:p=Path(bpy.path.abspath(st.output_dir))
    else:
        name=sc.render.filepath
        if name:
            p=Path(bpy.path.abspath(name))
            if not name.endswith(('/',chr(92))) and not p.is_dir():p=p.parent
        else:p=Path(bpy.path.abspath('//')) if bpy.data.filepath else config().parent
        p=p/'ColorLabels'
    p.mkdir(parents=True,exist_ok=True)
    return p
def composite(c,where,w,h,tags,source=None):
    from PIL import Image
    sc=c.scene
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)/'base.png'
        if source:
            base=Path(bpy.path.abspath(source))
            if not base.is_file():raise ValueError(ui('请选择原图','Choose a source image'))
        else:
            rr=bpy.data.images.get('Render Result')
            if rr is None:raise ValueError(ui('请先渲染或选择原图','Render first or select a source image'))
            opts=sc.render.image_settings
            old=opts.file_format,opts.color_mode,opts.color_depth
            try:
                opts.file_format='PNG';opts.color_mode='RGBA';opts.color_depth='8'
                rr.save_render(str(base),scene=sc)
            finally:opts.file_format,opts.color_mode,opts.color_depth=old
        with Image.open(base) as im:
            if im.size!=(w,h):raise ValueError(ui('原图尺寸与相机画幅不符','Source size differs from camera output'))
            overlay=Path(tmp)/'labels.png'
            write_png(str(overlay),c,w,h,tags)
            with Image.open(overlay) as labels:
                Image.alpha_composite(im.convert('RGBA'),labels).save(where,'PNG')
def export_set(c,manual=False):
    sc=c.scene;st=sc.cc_style
    w,h,tags=render_tags(c)
    if not tags:raise ValueError(ui_text('相机内没有启用的标注'))
    folder=folder_for(sc)
    original=Path(sc.render.filepath)
    name=original.stem if original.suffix and not sc.render.filepath.endswith(('/',chr(92))) else Path(sc.render.frame_path()).stem
    base=bpy.path.clean_name(name or sc.name)+'_'+stamp()
    if not manual:
        if st.include_png:write_png(str(folder/(base+'_labels.png')),c,w,h,tags)
        if st.include_svg:(folder/(base+'_labels.svg')).write_text(svg_text(w,h,tags,sc.cc_dark),encoding='utf8')
        if st.include_pdf:write_pdf(folder/(base+'_labels.pdf'),c,w,h,tags)
        if not any((st.include_png,st.include_svg,st.include_pdf,st.include_mix)):raise ValueError(ui('请选择输出格式','Select a format'))
    if manual or st.include_mix:
        if manual and st.use_file and not st.original:raise ValueError(ui('请选择原图','Choose a source image'))
        composite(c,folder/(base+'_composite.png'),w,h,tags,st.original if manual and st.use_file else None)
    last_message[sc.name]=str(folder)
    return str(folder)
queue=[]
@persistent
def after_render(sc,*args):
    if sc.cc_style.export_auto and sc.cc_tags:
        queue.append((sc.name,sc.frame_current))
        if bpy.app.background:dispatch(True)
def dispatch(force=False):
    if queue and (force or not bpy.app.is_job_running('RENDER')):
        name,frame=queue.pop(0)
        sc=bpy.data.scenes.get(name)
        if sc:
            try:
                if sc.frame_current!=frame:raise ValueError(ui('帧已改变，未自动导出','Frame changed. Export skipped'))
                with bpy.context.temp_override(scene=sc):export_set(bpy.context)
            except Exception as ex:
                last_message[name]=str(ex)
                print('Color Cards:',ex)
    return .75
@persistent
def reset_cache(*args):
    global active,hover
    active=hover=None;guides.clear()
    screens.clear();queue.clear();checks.clear();texture_samples.clear();pixcache.clear();preview.clear();zoom_refs.clear()
@persistent
def dirty(sc,dg):
    screens.clear()
    if dg.id_type_updated('IMAGE'):pixcache.clear();texture_samples.clear()
class CC_OT_more(Operator):
    bl_idname='ccard.more'
    bl_translation_context='NixxCards'
    bl_label='Manage colors'
    bl_options={'UNDO'}
    op:S()
    arg:S()
    def invoke(self,c,e):
        if self.op in {'clean','delete','sync'}:return c.window_manager.invoke_confirm(self,e,title={'clean':ui_text('清理无效标注'),'delete':ui_text('删除选中标注'),'sync':ui_text('根据材质重写变化标注的标题、说明和色值')}[self.op])
        return self.execute(c)
    def execute(self,c):
        sc=c.scene;tags=sc.cc_tags;st=sc.cc_style;s=get(c);op=self.op
        try:
            if op in {'clean','delete','sync','number','clear'}:backup(sc)
            if op=='composite':self.report({'INFO'},export_set(c,True))
            elif op=='backups':
                path=backup_dir(sc);path.mkdir(parents=True,exist_ok=True)
                bpy.ops.wm.path_open(filepath=str(path))
            elif op=='outputs':bpy.ops.wm.path_open(filepath=str(folder_for(sc)))
            elif op=='fields':
                choices={'MIN':'chip name','DESIGN':'chip brand code name','BUILD':'chip number brand code name','EN':'chip number brand code name','TECH':'chip code hex rgb'}
                st.custom=True
                for k in field_names:setattr(st,'field_'+k,k in choices[self.arg].split())
                st.label_lang='EN' if self.arg=='EN' else 'ZH'
            elif op=='fav':
                key='|'.join(records[rowid(s)][:2])
                f=prefs.setdefault('fav',[])
                if key in f:f.remove(key)
                else:f.insert(0,key)
                saveprefs()
            elif op=='goto':
                r=records[int(self.arg)];s.book=r[0];s.query=r[1];remember(int(self.arg))
            elif op=='query':s.query=self.arg
            elif op=='page':s.offset=max(0,int(self.arg))
            elif op=='preset':
                col,bg,r,route,end,dark=presets[self.arg]
                st.text=st.lead=st.border=col;st.bg=bg;st.radius=r;st.route=route;st.end=end;sc.cc_dark=dark
                st.auto=False;st.thick=1;st.alpha=1
            elif op=='save':
                if not st.preset.strip():raise ValueError(ui_text('请填写预设名称'))
                prefs.setdefault('styles',{})[st.preset]=[snapshot(st,stylekeys),sc.cc_dark];saveprefs()
            elif op=='use':
                data,dark=prefs['styles'][self.arg];assign(st,data);sc.cc_dark=dark;st.preset=self.arg
            elif op in {'clean','delete'}:
                for j in reversed(range(len(tags))):
                    if (not valid(tags[j],sc) if op=='clean' else tags[j].chosen):tags.remove(j)
            elif op=='safe':
                issues=[];render_tags(c,issues)
                self.report({'WARNING'} if issues else {'INFO'},' / '.join(issues) or ui_text('当前相机未发现越界'))
            elif op=='sync':
                pixcache.clear();texture_samples.clear();checks.clear();count=0
                for i,col,image in changes(c):
                    t=tags[i]
                    if col is None:continue
                    ids=results(t.book if (t.book,t.code) in lookup else s.book,hx(col))
                    if not ids:continue
                    r=records[ids[0]]
                    t.en_title=''
                    t.title=('≈ ' if hx(r[4])!=hx(col) else '')+label(r)
                    t.detail=detail(r).replace(hx(r[4]),hx(col));t.match_hex=hx(r[4])
                    t.rgb=col;t.image_name=image;t.book=r[0];t.code=r[1]
                    if t.face>=0:t.material_name=material_at(t,c.evaluated_depsgraph_get())
                    count+=1
                self.report({'INFO'},(f'Synced {count} labels' if english_ui() else f'已同步 {count} 条'))
            else:
                selected=[t for t in tags if t.chosen]
                for j,t in enumerate(tags):
                    if op=='number':t.number=f'{st.prefix}{j+1:02}'
                    elif op=='clear':t.number=''
                    elif op=='all':t.chosen=True
                    elif op=='none':t.chosen=False
                    elif op=='lock' and t.chosen:t.locked=self.arg=='1'
                    elif op=='visible' and t.chosen:t.enabled=self.arg=='1'
            redraw(c);return {'FINISHED'}
        except Exception as ex:self.report({'WARNING'},str(ex));return {'CANCELLED'}
def more(l,op,text,arg=''):
    b=l.operator('ccard.more',text=text);b.op=op;b.arg=str(arg)
def fold(l,obj,key):
    l.prop(obj,key,icon='TRIA_DOWN' if getattr(obj,key) else 'TRIA_RIGHT',emboss=False)
    return getattr(obj,key)
def library(l,c,s):
    if not fold(l,s,'library'):return
    b=l.box();b.prop(s,'mode',expand=True)
    if s.mode=='project':
        r=b.row(align=True);r.prop(c.scene.cc_style,'scope',text='')
        try:items=list(dict.fromkeys(row[2] for row in table(c) if row[2]))
        except Exception as ex:b.label(text=str(ex));return
    else:
        items=[]
        for key in prefs.get(s.mode,[]):
            book,_,code=key.partition('|');ensure_book(book)
            idx=lookup.get(('NIPPON_QTC' if book.startswith('NIPPON') else book,code))
            if idx is not None and idx not in items:items.append(idx)
    n=min(s.offset,max(0,(len(items)-1)//6))
    for j,i in enumerate(items[n*6:n*6+6]):
        palette_colors[s.as_pointer(),j]=linear([q/255 for q in bytes.fromhex(i[1:])]) if isinstance(i,str) else records[i][4]
        row=b.row(align=True).split(factor=.23,align=True)
        row.prop(s,'chiplib'+str(j),text='')
        if isinstance(i,str):more(row,'query',i+ui_text('  ·  查近色'),i)
        else:more(row,'goto',label_for(records[i],english_ui())+'  '+hx(records[i][4]),i)
    if not items:b.label(text=ui_text('暂无颜色'))
    if len(items)>6:
        r=b.row(align=True);more(r,'page',ui_text('上一页'),n-1);r.label(text=f'{n+1}/{(len(items)+5)//6}');more(r,'page',ui_text('下一页'),n+1)
field_names={'chip':('色块','Swatch'),'brand':('品牌','Brand'),'code':('色号','Code'),'name':('颜色名称','Name'),'number':('编号','Number'),'hex':('HEX','HEX'),'rgb':('RGB','RGB'),'material':('材质名','Material'),'object':('物体名','Object'),'note':('自定义备注','Note'),'image':('图片缩略图','Thumbnail')}
def section(l,st,key,zh,en):
    key='open_'+key
    box=l.box()
    box.prop(st,key,text=ui(zh,en),icon='TRIA_DOWN' if getattr(st,key) else 'TRIA_RIGHT',emboss=False)
    return box if getattr(st,key) else None
def shortcut_ui(b,c):
    km=c.window_manager.keyconfigs.user.keymaps.get('3D View')
    if not km:return
    item=next((it for it in km.keymap_items if it.idname=='ccard.toggle'),None)
    if not item:return
    b.prop(item,'active',text=ui('连续标注快捷键','Continuous labeling shortcut'))
    b.prop(item,'type',text='',full_event=True)
    duplicates=set()
    for group in c.window_manager.keyconfigs.user.keymaps:
        if group.space_type not in ('EMPTY','VIEW_3D'):continue
        for it in group.keymap_items:
            if it.active and it.idname!=item.idname and it.type==item.type and (it.any or (it.shift,it.ctrl,it.alt,it.oskey,it.key_modifier)==(item.shift,item.ctrl,item.alt,item.oskey,item.key_modifier)):
                duplicates.add(group.name+' / '+it.name)
    if duplicates:
        b.label(text=ui('可能冲突','Possible conflict'),icon='ERROR')
        for desc in sorted(duplicates)[:5]:b.label(text=desc)
    else:b.label(text=ui('未发现同键绑定','No matching shortcuts'))
def lookup_panel(l,c,s):
    library(l,c,s)
    l.prop(s,'book',text=ui_text('色库'))
    l.prop(s,'query',text='',icon='VIEWZOOM')
    l.label(text=ui_text('输入色号、中文名、#HEX 或 R,G,B'))
    r=l.row(align=True);r.prop(s,'sample',text='');action(r,ui_text('找近色'),'sample');action(r,ui_text('读取材质'),'read')
    ids=results(s.book,s.query)
    if ids:
        query=s.query.strip()
        target=None
        if re.fullmatch('#[a-fA-F0-9]{6}',query):target=bytes.fromhex(query[1:])
        elif re.fullmatch(r'\d{1,3}\s*[,，]\s*\d{1,3}\s*[,，]\s*\d{1,3}',query):target=list(map(int,re.split('[,，]',query)))
        if target:
            ref=lab(linear([v/255 for v in target]))
            l.label(text=ui_text('前 5 个相近色 · ΔE00 越小越接近'))
        for j,i in enumerate(ids[s.page*6:s.page*6+6]):
            card=records[i]
            r=l.row(align=True);split=r.split(factor=.25,align=True)
            split.prop(s,'chip'+str(j),text='')
            b=split.operator('ccard.do',text=(f'Δ{de(ref,card[5]):.2f}  ' if target and i in ids[:5] else '')+card[1]+'  '+card_name(card,english_ui()),depress=j==s.pick)
            b.op='pick';b.num=j
        r=l.row(align=True);prev=r.row();prev.enabled=s.page>0;action(prev,ui_text('上一页'),'page',-1)
        r.label(text=f'{s.page+1}/{(len(ids)+5)//6} · {len(ids)}')
        nxt=r.row();nxt.enabled=(s.page+1)*6<len(ids);action(nxt,ui_text('下一页'),'page',1)
        a=records[rowid(s)]
        box=l.box()
        r=box.row(align=True);r.label(text=label_for(a,english_ui()))
        more(r,'fav',ui_text('取消收藏') if '|'.join(a[:2]) in prefs.get('fav',[]) else ui_text('收藏'))
        if a[0].startswith('NIPPON'):
            box.label(text=(card_name(a,english_ui()) or ui_text('未收录'))+'  ·  '+(ui_text('第 ')+a[3]+ui_text(' 页') if a[3] else ui_text('实物页码未核实')))
            box.operator('ccard.page',text=ui_text('登记实物页码'))
        box.prop(s,'reference',text=ui_text('原始 sRGB'))
        box.label(text=hx(a[4])+'   RGB  %d, %d, %d'%srgb(a[4]))
        h,u,v=colorsys.rgb_to_hsv(*(i/255 for i in srgb(a[4])))
        box.label(text=f'HSV  {h*360:.0f}°   {u:.0%}   {v:.0%}')
        box.label(text=ui_text('线性  %.4f   %.4f   %.4f')%a[4])
        box.label(text=ui_text('千通彩 · 立邦 1988 · 屏幕模拟色') if a[0]=='NIPPON_QTC' else ui_text('PANTONE · COLOR_HELPER 本地参考'),icon='INFO')
        r=box.row(align=True);action(r,ui_text('复制 HEX'),'copy');action(r,ui_text('应用到材质'),'apply')
        if a[7]:box.operator('wm.url_open',text=ui_text('千通彩 · 查看色号'),icon='URL').url=a[7]
        l.label(text=ui_text('拖左侧色块到节点或材质颜色框'))
    else:l.label(text=ui_text('未匹配，请检查色库或关键词'))
    l.operator('ccard.import_meta',text=ui_text('仅导入立邦页码 CSV'))
def panel(l,c):
    s=get(c);st=c.scene.cc_style
    if c.area.type!='VIEW_3D':lookup_panel(l,c,s);return
    box=section(l,st,'lookup','色卡查询与收藏','Color lookup & favorites')
    if box:lookup_panel(box,c,s)
    b=section(l,st,'place','添加标注','Add labels')
    if b:
        b.prop(s,'book',text=ui_text('色库'))
        ids=results(s.book,s.query)
        b.prop(s,'material')
        b.label(text=ui_text('原图色块 · ≈ 表示近似色号') if s.material else ui_text('使用当前选中的色卡'))
        if ids:
            b.operator('ccard.mark',text=ui_text('添加标注'),icon='GREASEPENCIL')
            b.label(text=ui_text('从表面按住左键拖出，松开完成'))
        if not ids:b.label(text=ui('请清除查询条件或选择色卡','Clear the search or select a card'))
    b=section(l,st,'basic','显示、语言与相机','Display, language & camera')
    if b:
        b.prop(c.scene,'cc_show',text=ui_text('显示视图标注'))
        b.prop(c.scene.cc_style,'label_lang')
        if english_labels(c.scene):b.label(text=ui_text('英文色名为译名，非官方名称'),icon='INFO')
        if camera_mode(c):
            b.prop(c.scene,'cc_size',text=ui_text('成图标注大小'))
            b.label(text=ui('相机预览使用成图比例','Camera uses render scale'),icon='CAMERA_DATA')
        else:
            b.prop(c.scene.cc_style,'zoom')
            b.prop(c.scene.cc_style,'view_size',slider=True)
        b.prop(c.scene,'cc_dark',text=ui_text('标注暗色背景'))
        if c.mode=='EDIT_MESH':
            b.label(text=ui_text('网格编辑中 · 已禁用标注拖动'),icon='LOCKED')
        else:
            b.label(text=ui_text('Alt + 左键拖动标签 · Esc 还原'))
        st=c.scene.cc_style
        b.prop(st,'separate')
        if st.separate:
            if camera_mode(c):
                b.label(text=ui_text('独立排版 · ')+c.scene.camera.name,icon='CAMERA_DATA')
                b.prop(st,'only')
            else:b.label(text=ui_text('共享布局 · 数字键盘 0 进入相机'))
    b=l.box()
    if fold(b,st,'content'):
        row=b.grid_flow(columns=3,align=True)
        for code,cn,en in [('MIN','极简','Minimal'),('DESIGN','设计','Design'),('BUILD','施工','Build'),('EN','国际','English'),('TECH','技术','Technical')]:
            more(row,'fields',ui(cn,en),code)
        b.prop(st,'custom')
        if st.custom:
            g=b.grid_flow(columns=2,align=True)
            for key,pair in field_names.items():g.prop(st,'field_'+key,text=ui(*pair))
            if st.field_note:b.label(text=ui('展开列表中的标注填写备注','Expand a label to edit its note'))
            if not any(getattr(st,'field_'+key) for key in field_names):b.label(text=ui('请选择显示内容','Select content to display'),icon='ERROR')
    b=l.box()
    b.prop(st,'expanded',icon='TRIA_DOWN' if st.expanded else 'TRIA_RIGHT',emboss=False)
    if st.expanded:
        b.prop(st,'font')
        if st.font=='CUSTOM':b.prop(st,'path')
        b.prop(st,'size')
        b.prop(st,'weight')
        b.prop(st,'text')
        b.prop(st,'lead')
        if c.scene.cc_dark:b.prop(st,'bg');b.prop(st,'alpha')
        for key in ('border','thick','radius','chip','pad','spacing','route','end','auto'):b.prop(st,key)
        if st.auto:b.prop(st,'backdrop')
        grid=b.grid_flow(columns=2,align=True)
        for name in presets:more(grid,'preset',ui_text(name),name)
        r=b.row(align=True);r.prop(st,'preset',text=ui_text('自定义名称'));more(r,'save',ui_text('保存样式'))
        for name in prefs.get('styles',{}):more(b,'use',name,name)
    b=section(l,st,'layout','智能排版与安全边距','Layout & safe margins')
    if b:
        b.prop(st,'smart');b.prop(st,'margin');b.prop(st,'fit')
        if c.scene.cc_tags:
            row=b.row(align=True)
            button(row,'LEFT',ui_text('左对齐'));button(row,'RIGHT',ui_text('右对齐'))
            row=b.row(align=True)
            button(row,'SPACE',ui_text('纵向等距'));button(row,'AVOID',ui_text('自动避让'))
            b.prop(st,'gap')
            if st.separate and camera_mode(c):button(b,'RESET',ui_text('恢复本机位共享位置'))
    b=section(l,st,'list',f'标注列表 ({len(c.scene.cc_tags)})',f'Labels ({len(c.scene.cc_tags)})')
    if b:
        if not c.scene.cc_tags:b.label(text=ui('暂无标注','No labels'))
        if c.scene.cc_tags:
            r=b.row(align=True)
            r.label(text=(f'Labels ({len(c.scene.cc_tags)})' if english_ui() else f'标注 ({len(c.scene.cc_tags)})'))
            action(r,ui_text('全部展开'),'expand')
            action(r,ui_text('全部收起'),'collapse')
            r=b.row(align=True);more(r,'all',ui_text('全选'));more(r,'none',ui_text('取消选择'))
            if any(t.chosen for t in c.scene.cc_tags):
                r=b.row(align=True)
                for op,txt,v in [('visible',ui_text('显示'),1),('visible',ui_text('隐藏'),0),('lock',ui_text('锁定'),1),('lock',ui_text('解锁'),0),('delete',ui_text('删除'),0)]:more(r,op,txt,v)
            for j,t in enumerate(c.scene.cc_tags):
                r=b.row(align=True)
                r.prop(t,'chosen',text='',icon='CHECKBOX_HLT' if t.chosen else 'CHECKBOX_DEHLT',toggle=True)
                r.prop(t,'expanded',text=list_title(t) or (f'Label {j+1}' if english_ui() else f'标注 {j+1}'),icon='TRIA_DOWN' if t.expanded else 'TRIA_RIGHT',emboss=False)
                r.prop(t,'enabled',text='',icon='HIDE_OFF' if t.enabled else 'HIDE_ON',toggle=True)
                r.prop(t,'locked',text='',icon='LOCKED' if t.locked else 'UNLOCKED',toggle=True)
                delete=r.operator('ccard.do',text='',icon='TRASH')
                delete.op='del';delete.num=j
                if t.expanded:
                    b.prop(t,'number')
                    b.prop(t,'note')
                    b.prop(t,'follow')
                    if st.route=='FREE':b.prop(t,'bend')
                    if translated_title(t):
                        b.label(text=display(t))
                        b.prop(t,'en_title',text='Title' if english_ui() else '英文标题')
                    else:b.prop(t,'title',text='')
                    b.prop(t,'detail',text='')
                    if t.image_name:b.label(text=ui_text('图片 · ')+t.image_name)
                    if t.match_hex and t.match_hex!=hx(t.rgb):b.label(text=ui_text('采样 ')+hx(t.rgb)+ui_text('  色卡 ')+t.match_hex)
                    if st.separate and camera_mode(c):
                        button(b,'HIDE',ui_text('在本相机隐藏') if visible_cam(t,c.scene) else ui_text('在本相机显示'),j)
                        p=placement(t,c.scene)
                        if p!=t:b.prop(p,'delta',text=ui_text('机位偏移'))
                    else:b.prop(t,'delta',text=ui_text('偏移'))
    b=section(l,st,'output','出图与自动导出','Render & export')
    if b:
        w,h=dimensions(c.scene)[-2:]
        b.prop(c.scene,'cc_size',text=ui_text('成图标注大小'))
        b.label(text=ui_text('相机 · ')+(c.scene.camera.name if c.scene.camera else ui_text('未设置')))
        b.operator('ccard.output',text=(f'Transparent PNG  {w} × {h}' if english_ui() else f'透明 PNG  {w} × {h}')).kind='PNG'
        b.operator('ccard.svg',text=(f'Render SVG  {w} × {h}' if english_ui() else f'成图 SVG  {w} × {h}')).viewport=False
        b.operator('ccard.svg',text=ui_text('当前视口 SVG')).viewport=True
        b.operator('ccard.output',text=ui('矢量标注 PDF','Vector labels PDF')).kind='PDF'
        b.operator('ccard.output',text=ui('多相机 PNG + SVG','All cameras PNG + SVG')).kind='BATCH'
        b.prop(st,'output_dir')
        b.prop(st,'export_auto')
        if st.export_auto:
            row=b.grid_flow(columns=2)
            for key in ('include_png','include_svg','include_pdf','include_mix'):row.prop(st,key)
        b.prop(st,'use_file')
        if st.use_file:b.prop(st,'original')
        more(b,'composite',ui('一键合成成图 · 另存 PNG','Composite to new PNG'))
        more(b,'outputs',ui('打开输出目录','Open output folder'))
        if c.scene.name in last_message:b.label(text=last_message[c.scene.name])
    box=section(l,st,'schedule','色卡表与材料表','Schedules')
    if box:
        box.prop(st,'scope',text='')
        row=box.row(align=True)
        row.operator('ccard.output',text=ui_text('可视表 HTML')).kind='HTML'
        row.operator('ccard.output',text=ui_text('明细 CSV')).kind='CSV'
        box.operator('ccard.output',text=ui_text('Excel 材料表')).kind='XLSX'
    b=l.box()
    if fold(b,st,'tools'):
        for obj,key in ((s,'top'),(st,'hover'),(st,'snap')):b.prop(obj,key)
        b.label(text=ui_text('Shift 多选 · 双击编辑 · Ctrl 暂停吸附'))
        b.label(text=ui_text('Alt 拖端点换表面，拖自由折点改线'))
        b.prop(st,'prefix')
        r=b.row(align=True);more(r,'number',ui_text('自动编号'));more(r,'clear',ui_text('清除编号'))
        r=b.row(align=True);more(r,'safe',ui_text('检查成图范围'));more(r,'clean',ui_text('清理失效'))
        r=b.row(align=True);r.operator('ccard.output',text=ui_text('备份标注')).kind='JSON';r.operator('ccard.restore',text=ui_text('恢复备份'))
        more(b,'sync',ui_text('同步已跟踪材质'))
        b.prop(st,'autosave')
        more(b,'backups',ui('打开自动备份目录','Open backup folder'))
        bad=sum(not valid(t,c.scene) for t in c.scene.cc_tags)
        if bad:more(b,'clean',(f'Remove {bad} invalid labels' if english_ui() else f'清理 {bad} 条失效标注'))
        if c.scene.cc_show and c.scene.cc_tags:
            changed=pending(c)
            if any(col is not None for i,col,img in changed):more(b,'sync',ui_text('材质颜色变化 · 点击同步'))
            if any(col is None for i,col,img in changed):b.label(text=ui_text('部分材质无法读取，请重新采样'),icon='ERROR')
    b=section(l,st,'shortcuts','快捷键与冲突检查','Keyboard shortcuts')
    if b:shortcut_ui(b,c)
class CC_PT_view(Panel):
    bl_translation_context='NixxCards'
    bl_label='Color Lookup & Labels'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Nixx Colors'
    def draw(self,c):panel(self.layout,c)
class CC_PT_node(Panel):
    bl_translation_context='NixxCards'
    bl_label='Color Lookup'
    bl_space_type='NODE_EDITOR'
    bl_region_type='UI'
    bl_category='Nixx Colors'
    def draw(self,c):panel(self.layout,c)
classes=(CC_OT_more,CC_OT_restore,CC_OT_toggle,CC_OT_watch,CC_OT_edit,CC_Placement,CC_Style,CC_OT_layout,CC_OT_output,CC_OT_drag,CC_OT_page,CC_Picker,CC_Tag,CC_OT_do,CC_OT_csv,CC_OT_mark,CC_OT_svg,CC_PT_view,CC_PT_node)
def register():
    global handler
    load()
    translate_setup()
    for cls in classes:bpy.utils.register_class(cls)
    bpy.types.WindowManager.cc_picker=P(type=CC_Picker)
    bpy.types.Scene.cc_style=P(type=CC_Style)
    bpy.types.Scene.cc_tags=bpy.props.CollectionProperty(type=CC_Tag)
    bpy.types.Scene.cc_size=bpy.props.FloatProperty(translation_context='NixxCards',name='Render label size',min=.25,max=5,default=1)
    bpy.types.Scene.cc_show=B(name='Show all viewport labels',translation_context='NixxCards',default=True,update=visibility_update)
    bpy.types.Scene.cc_dark=B(translation_context='NixxCards',name='Dark label background',description='Turn off for a transparent fill. Borders, swatches, leaders and text remain in the viewport, PNG and SVG',default=True,update=lambda self,c:redraw(c) if c.screen else None)
    cfg=bpy.context.window_manager.keyconfigs.addon
    if cfg:
        km=cfg.keymaps.new(name='3D View',space_type='VIEW_3D',region_type='WINDOW')
        kmi=km.keymap_items.new('ccard.drag','LEFTMOUSE','PRESS',alt=True,head=True)
        keymaps.append((km,kmi))
        hot=km.keymap_items.new('ccard.toggle','M', 'PRESS',ctrl=True,alt=True,shift=True)
        hot.active=False
        keymaps.append((km,hot))
        for op,event,val,shift in [('watch','MOUSEMOVE','ANY',False),('watch','LEFTMOUSE','PRESS',False),('watch','RIGHTMOUSE','PRESS',False),('watch','ESC','PRESS',False),('drag','LEFTMOUSE','PRESS',True),('drag','LEFTMOUSE','DOUBLE_CLICK',False)]:
            keymaps.append((km,km.keymap_items.new('ccard.'+op,event,val,shift=shift,head=True)))
    bpy.app.handlers.render_complete.append(after_render)
    bpy.app.handlers.load_post.append(reset_cache)
    bpy.app.handlers.depsgraph_update_post.append(dirty)
    bpy.app.timers.register(dispatch,first_interval=.75,persistent=True)
    bpy.app.timers.register(periodic,first_interval=15,persistent=True)
    mount_header()
    handler=bpy.types.SpaceView3D.draw_handler_add(draw,(),'WINDOW','POST_PIXEL')
def unregister():
    for seq,fn in [(bpy.app.handlers.render_complete,after_render),(bpy.app.handlers.load_post,reset_cache),(bpy.app.handlers.depsgraph_update_post,dirty)]:
        if fn in seq:seq.remove(fn)
    for fn in (dispatch,periodic):
        if bpy.app.timers.is_registered(fn):bpy.app.timers.unregister(fn)
    reset_cache()
    bpy.app.translations.unregister(__name__)
    unmount_header()
    bpy.types.SpaceView3D.draw_handler_remove(handler,'WINDOW')
    for km,kmi in keymaps:km.keymap_items.remove(kmi)
    keymaps.clear()
    del bpy.types.Scene.cc_style,bpy.types.Scene.cc_dark,bpy.types.Scene.cc_size,bpy.types.Scene.cc_tags,bpy.types.Scene.cc_show,bpy.types.WindowManager.cc_picker
    for cls in reversed(classes):bpy.utils.unregister_class(cls)