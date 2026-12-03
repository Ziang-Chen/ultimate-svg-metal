"""Edit named SVG components, visible use instances, and unique text labels."""
import argparse
import colorsys
import copy
import io
import re
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image, ImageColor
from resvg_py import svg_to_bytes

SVG = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}href"
ET.register_namespace("", SVG[1:-1])
ET.register_namespace("xlink", XLINK[1:].split("}")[0])
HUES = {"red": 2, "orange": 28, "yellow": 50, "green": 133, "teal": 175,
        "blue": 216, "purple": 280, "pink": 329}
ORDER = {"leftmost": 0, "second from left": 1, "third from left": 2, "rightmost": -1}
FRAGMENT = re.compile(r"^url\(\s*['\"]?#([^)'\"\s]+)['\"]?\s*\)$")
META = {SVG + tag for tag in ("defs", "style", "title", "desc", "metadata", "symbol", "clipPath", "mask", "pattern", "marker")}
def label(el):
    return el.tag.rsplit("}", 1)[-1]

def parents(root):
    return {child: parent for parent in root.iter() for child in parent}

def tokens(name):
    return [w[:-1] if len(w)>3 and w.endswith("s") and not w.endswith("ss") else w
            for w in re.findall(r"[a-z0-9]+", name.lower())
            if w not in {"the", "a", "of", "only", "on", "at"}]

def visible_nodes(root):
    def visit(el):
        if el.tag in META:
            return
        yield el
        for child in el:
            yield from visit(child)
    return list(visit(root))

def svg_alpha(root, selected, width=256, geometry=False):
    """Render the selected element in its original ancestor coordinate system."""
    mapping=parents(root)
    path=[]
    cur=selected
    while cur is not root:
        parent=mapping[cur]
        path.append(list(parent).index(cur))
        cur=parent
    doc=copy.deepcopy(root)
    cur=doc
    for index in reversed(path):
        keep=cur[index]
        for child in list(cur):
            if child is not keep and child.tag not in META:
                cur.remove(child)
        cur=keep
        if geometry and cur.get("display")=="none":
            cur.attrib.pop("display")
        if geometry and cur.get("opacity")=="0":
            cur.attrib.pop("opacity")
    # Constrain the longest rendered edge for very tall artwork as well.
    view = [float(v) for v in doc.get("viewBox").replace(",", " ").split()]
    doc.set("width", str(view[2]))
    doc.set("height", str(view[3]))
    edge = {"width": width} if view[2] >= view[3] else {"height": width}
    data=svg_to_bytes(svg_string=ET.tostring(doc, encoding="unicode"), **edge)
    return Image.open(io.BytesIO(data)).convert("RGBA").getchannel("A")

def bounds(root,node):
    width=384
    mask=svg_alpha(root,node,width,geometry=True)
    box=mask.getbbox()
    if not box:raise ValueError("component has no visible area")
    x,y,w,h=map(float,root.get("viewBox").replace(","," ").split())
    if abs((w/h)/(mask.width/mask.height)-1)>.015:
        raise ValueError("viewport and viewBox aspect ratios differ")
    return (x+box[0]*w/mask.width,y+box[1]*h/mask.height,
            x+box[2]*w/mask.width,y+box[3]*h/mask.height)

def translate_zh(text):
    text=text.strip().strip("。.")
    # Chinese component names may also be quoted SVG IDs. This is a small,
    # explicit vocabulary; the file's SVG ID remains the source of identity.
    terms={"背景":"background","右边的咖啡杯":"right mug","左边的咖啡杯":"left mug","遮阳篷":"awning",
           "车篮":"basket","舷窗玻璃":"porthole glass","火箭外壳":"rocket hull",
           "左侧尾焰":"lower left exhaust flame","网格线":"horizontal gridlines",
           "窗台花丛":"window flowers","自行车轮组":"bicycle wheels"}
    colors={"红":"red","黄":"yellow","橙":"orange","紫":"purple","蓝":"blue","绿":"green","青":"teal","粉":"pink"}
    for old,new in terms.items():text=text.replace(old,new)
    text=re.sub('[「」『』]','',text)
    m=re.fullmatch(r"(?:把|将)(.+?)的([红黄橙紫蓝绿青粉])色(?:改为|改成|换成)([红黄橙紫蓝绿青粉])色",text)
    if m:return f"recolor {m[1]} from {colors[m[2]]} to {colors[m[3]]}"
    m=re.fullmatch(r"(?:把|将)(.+?)向([左右上下])(?:平移|移动)(\d+(?:\.\d+)?)%",text)
    if m:return f"move {m[1]} {dict(左='left',右='right',上='up',下='down')[m[2]]} {m[3]}%"
    m=re.fullmatch(r"(隐藏|显示)(.+)",text)
    if m:return ("hide " if m[1]=="隐藏" else "show ")+m[2]
    m=re.fullmatch(r"(?:把|将)(.+?)的不透明度(?:调到|设为)(\d+)%",text)
    if m:return f"set {m[1]} opacity to {m[2]}%"
    m=re.fullmatch(r"(?:把|将)(.+?)(?:改为|改成|换成|设为)(.+)",text)
    if m:
        word=m[2].strip().removesuffix("色")
        named={**colors,"黑":"black","白":"white","灰":"gray","金":"gold","棕":"brown"}
        return f"recolor {m[1].strip()} to {named.get(word,word)}"
    return text

def select_group(root,name,resolver=None,prompt=""):
    visible=visible_nodes(root)
    literal=[e for e in visible if e.get("id")==name.strip() and label(e) in
             {"g","path","rect","circle","ellipse","line","polyline","polygon","text","tspan","use"}]
    if len(literal)==1:return literal[0]
    if len(literal)>1:raise ValueError("component ID is ambiguous")
    name=name.strip().lower()
    wanted=set(tokens(name))
    if not wanted:raise ValueError("missing component name")
    candidates=[e for e in visible if e.get("id") and e.tag==SVG+"g"]
    exact=[e for e in candidates if tokens(e.get("id"))==tokens(name)]
    alternatives=exact or [e for e in candidates if wanted.issubset(tokens(e.get("id")))]
    if not alternatives and resolver is not None:
        chosen=resolver.choose(name,prompt,[e.get("id") for e in candidates])
        alternatives=[e for e in candidates if e.get("id")==chosen]
    if len(alternatives)!=1:raise ValueError(f"component {name!r} has {len(alternatives)} matches")
    return alternatives[0]

def simple_centers(root, elements):
    mapping=parents(root)
    if not elements:return None
    name=(elements[0].get('href') or elements[0].get(XLINK) or '').lstrip('#')
    templates=[x for x in root.iter() if x.get('id')==name]
    if len(templates)!=1 or templates[0].tag!=SVG+'circle':return None
    template=templates[0]
    if any(k in template.attrib for k in ('transform','clip-path','mask','filter')):return None
    x,y,w,h=map(float,root.get('viewBox').replace(',',' ').split())
    result=[]
    try:
        for el in elements:
            if (el.get('href') or el.get(XLINK))!='#'+name:return None
            ancestor=el
            while ancestor is not root:
                if any(k in ancestor.attrib for k in ('transform','clip-path','mask','filter')):return None
                ancestor=mapping[ancestor]
            cx=float(el.get('x',0))+float(template.get('cx',0))
            cy=float(el.get('y',0))+float(template.get('cy',0));r=float(template.get('r'))
            if not (x+r<cx<x+w-r and y+r<cy<y+h-r):return None
            result.append(cx)
    except (KeyError,ValueError,TypeError):return None
    return result


def select(root,name,cache=None,resolver=None,prompt=""):
    pattern=r"(leftmost|rightmost|second from left|third from left) (.+?) in (.+)"
    m=re.fullmatch(pattern,name.strip(),re.I)
    if not m:
        group=select_group(root,name,resolver,prompt)
        return group,group.get("id")
    order,template,parent=m.groups()
    group=select_group(root,parent,resolver,prompt)
    elements=[]
    for el in group.iter(SVG+"use"):
        ref=(el.get("href") or el.get(XLINK) or "").lstrip("#")
        origin=el.get("data-component-source") or ref
        if set(tokens(template)).issubset(tokens(origin)):
            elements.append(el)
    key=("instances",group.get("id"),template.lower())
    positions=cache.get(key) if cache is not None else None
    if positions is None:
        positions=simple_centers(root,elements)
        if positions is None:
            boxes=[bounds(root,el) for el in elements]
            positions=[(b[0]+b[2])/2 for b in boxes]
        if cache is not None:cache[key]=positions
    targets=sorted(zip(positions,elements),key=lambda item:item[0])
    try:i=ORDER[order.lower()];center,el=targets[i]
    except IndexError:raise ValueError("requested instance is absent") from None
    if sum(abs(cx-center)<1 for cx,_ in targets)>1:raise ValueError("ambiguous horizontal instance order")
    return el,f"{group.get('id')}/{order}/{template}"

def rgba(value):
    if value.lower()=="transparent":return (0,0,0,0)
    return ImageColor.getcolor(value,"RGBA")

def hex_paint(rgb,alpha):
    channels=(*rgb,alpha) if alpha<255 else rgb
    return "#"+"".join(f"{c:02x}" for c in channels)

def colorize(value,source,target,peak=None,filtered_hue=None):
    try:r,g,b,alpha=rgba(value)
    except (ValueError,TypeError):return value
    if source is None:
        # A flat paint takes the chosen color exactly. Gradient stops preserve
        # their relative brightness, anchored at the brightest source stop.
        factor=max(r,g,b)/peak if peak else 1
        rgb=tuple(round(c*factor) for c in target[:3])
        return hex_paint(rgb, target[3] if target[3]<255 else alpha)
    h,s,v=colorsys.rgb_to_hsv(r/255,g/255,b/255)
    a=h*360
    windows={"red":(337,26),"orange":(10,39),"yellow":(30,74),"green":(67,165),
             "teal":(155,197),"blue":(196,265),"purple":(260,312),"pink":(302,346)}
    lo,hi=windows[source]
    match=(a>=lo or a<=hi) if lo>hi else lo<=a<=hi
    if not match or s<.23 or v<.20:return value
    if source=="red" and (s<.39 or v<(.34 if a<18 or a>345 else .55)):return value
    hue,sat,bright=colorsys.rgb_to_hsv(*(c/255 for c in target[:3]))
    rgb=tuple(round(c*255) for c in colorsys.hsv_to_rgb(hue if filtered_hue is None else filtered_hue,s*sat,v*bright))
    return hex_paint(rgb,target[3] if target[3]<255 else alpha)

def paint(root,group,source,target,*,palette=None):
    if source is not None and (source not in HUES or source==target):
        raise ValueError("Choose a different target and a supported source hue.")
    filtered_hue=HUES[target]/360 if source and target in HUES else None
    if filtered_hue is not None:
        # Keep the existing filtered palette and shade matching.
        target=tuple(round(255*c) for c in colorsys.hsv_to_rgb(HUES[target]/360,1,1))+(255,)
    elif palette is None:
        try:target=rgba(target)
        except ValueError as exc:raise ValueError("Enter a CSS color name or a hex color such as #2563eb.") from exc
    definition_blocks=list(root.iter(SVG+"defs"))
    defs=definition_blocks[0] if definition_blocks else None
    refs={}
    for block in definition_blocks:
        for el in block.iter():
            if el.get("id") and el not in refs.get(el.get("id"),()):
                refs.setdefault(el.get("id"),[]).append(el)
    def painted_nodes(node):
        if node.tag==SVG+"defs":return
        yield node
        for child in node:yield from painted_nodes(child)
    used={e.get("id") for e in root.iter() if e.get("id")}
    remapped={};pending=[];active=set()
    def fresh(old):
        new="edited-"+old
        while new in used:new+="-copy"
        used.add(new);return new
    def fork(old):
        if old in remapped:return remapped[old]
        if old in active or len(refs.get(old,[]))!=1:return None
        active.add(old)
        clone=copy.deepcopy(refs[old][0])
        changed=walk(clone)
        active.remove(old)
        if not changed:remapped[old]=None;return None
        ids={e.get("id"):fresh(e.get("id")) for e in clone.iter() if e.get("id")}
        for e in clone.iter():
            for k,val in list(e.attrib.items()):
                if k=="id":e.set(k,ids[val])
                elif k in ("href",XLINK) and val.startswith("#") and val[1:] in ids:e.set(k,"#"+ids[val[1:]])
                else:
                    ref=FRAGMENT.match(val)
                    if ref and ref[1] in ids:e.set(k,"url(#"+ids[ref[1]]+")")
        remapped[old]=ids[old];pending.append(clone);return ids[old]
    def walk(top):
        changed=0
        peaks={}
        # Presentation attributes have lower priority than inline paint styles.
        # Keep the rest of the style declarations and their precedence intact.
        for e in painted_nodes(top):
            style=e.get("style")
            if not style:continue
            other=[]
            for item in style.split(";"):
                key,sep,val=item.partition(":")
                key=key.strip().lower()
                if sep and key in {"fill","stroke","stop-color","color"} and "!important" not in val:
                    e.set(key,val.strip())
                elif item.strip():other.append(item)
            if other:e.set("style",";".join(other))
            else:e.attrib.pop("style",None)
        if source is None and palette is None:
            for grad in painted_nodes(top):
                if label(grad) not in {"linearGradient","radialGradient"}:continue
                stops=list(grad.iter(SVG+"stop"))
                levels=[]
                for stop in stops:
                    stop.attrib.setdefault("stop-color","black")
                    try:levels.append(max(rgba(stop.get("stop-color"))[:3]))
                    except ValueError:pass
                if levels:peaks.update(dict.fromkeys(stops,max(levels)))
        for e in painted_nodes(top):
            for k,val in list(e.attrib.items()):
                if k in ("fill","stroke","stop-color","color"):
                    ref=FRAGMENT.match(val)
                    if ref:
                        new=fork(ref[1])
                        if new: e.set(k,"url(#"+new+")");changed+=1
                    else:
                        if palette is None:
                            new=colorize(val,source,target,peaks.get(e),filtered_hue)
                        else:
                            try: new=palette.get(rgba(val),val)
                            except ValueError: new=val
                        if new!=val:e.set(k,new);changed+=1
                elif k in ("href",XLINK) and val.startswith("#") and label(e) in ("use","linearGradient","radialGradient","pattern"):
                    new=fork(val[1:])
                    if new:
                        if label(e)=="use" and not e.get("data-component-source"):e.set("data-component-source",val[1:])
                        e.set(k,"#"+new);changed+=1
        return changed
    # Material inherited by an individual marker may live on its parent series.
    mapping=parents(root)
    def inherited(node,key):
        while node is not None:
            declarations=dict((k.strip(),v.strip()) for k,sep,v in
                (item.partition(":") for item in node.get("style","").split(";")) if sep)
            value=declarations.get(key,node.get(key))
            if value is not None and value!="inherit":return value
            node=mapping.get(node)
        return None

    for key in ("fill","stroke","color"):
        if group.get(key) is not None:continue
        val=inherited(mapping.get(group),key)
        if val is not None:group.set(key,val)
    if source is None:
        for el in painted_nodes(group):
            if label(el) in {"path","rect","circle","ellipse","polyline","polygon","text","tspan","use"} and inherited(el,"fill") is None:
                el.set("fill","black")
    changed=walk(group)
    if not changed and (source is not None or palette is not None):raise ValueError("source paint unavailable in selected component")
    for new in pending:defs.append(new)
    return len(pending)

def apply(root,request,cache=None,resolver=None):
    text=translate_zh(request).strip().strip(".")
    group_move=re.fullmatch(r"(resize|skew|rotate|move) \{([^{}]+)\} (.+)",text,re.I)
    if group_move:
        names=[name.strip() for name in group_move[2].split(",")]
        if not all(re.fullmatch(r"[\w.-]+",name) for name in names) or len(names)!=len(set(names)):
            raise ValueError("List distinct layer IDs inside braces.")
        nodes={el.get("id"):el for el in visible_nodes(root) if el.get("id") in names}
        parent_map=parents(root)
        if len(nodes)!=len(names) or len({parent_map.get(el) for el in nodes.values()})!=1:
            raise ValueError("Choose layers under the same parent.")
        if not (" at (" in text.lower() or (group_move[1].lower()=="move" and group_move[3].lower().startswith("by ("))):
            raise ValueError("Specify a shared pivot or a translation in parent coordinates.")
        for name in names:
            event=apply(root,f"{group_move[1]} {name} {group_move[3]}",cache,resolver)
        return {"target":", ".join(names),"operation":event["operation"]}
    m=re.fullmatch(r'replace (?:text )?"([^"]+)" with "([^"]+)"',text,re.I)
    if m:
        matches=[el for el in visible_nodes(root) if el.tag==SVG+"text" and not len(el) and el.text==m[1]]
        if len(matches)!=1:raise ValueError("text must match one plain SVG text element")
        el=matches[0];el.text=m[2]
        if el.get("data-ocr")==m[1]:el.set("data-ocr",m[2])
        return {"target":m[1],"operation":"text"}
    # Canvas gestures report parent-local SVG coordinates. Keeping the pivot
    # in the command makes a drag replayable even under a transformed group.
    num=r"(-?(?:\d+(?:\.\d*)?|\.\d+))"
    point=r"\(\s*"+num+r"\s*,\s*"+num+r"\s*\)"
    palette_match=re.fullmatch(r"palette (.+?) (#[^ ]+.*)",text,re.I)
    if palette_match:
        palette={}
        for pair in palette_match[2].split(","):
            colors=re.fullmatch(r"\s*(#[0-9a-f]{6})\s*=\s*(#[0-9a-f]{6})\s*",pair,re.I)
            if not colors:raise ValueError("Use #rrggbb=#rrggbb for each color pair.")
            old=rgba(colors[1])
            if old in palette:raise ValueError("Each source color needs a single replacement.")
            palette[old]=colors[2].lower()
        node,name=select(root,palette_match[1],cache,resolver,text)
        return {"target":name,"operation":"color","private_definitions":paint(root,node,None,None,palette=palette)}
    path_match=re.fullmatch(r"draw(?: (?P<name>[a-z][\w.-]*))? on (?P<layer>.+?) in (?P<color>#[0-9a-f]{6}) (?P<path>.+)",text,re.I)
    if path_match:
        coordinate=r"-?(?:\d+(?:\.\d+)?|\.\d+)"
        vertex=r"\s*"+coordinate+r"[ ,]+"+coordinate+r"\s*"
        if not re.fullmatch(r"(?:M"+vertex+r"(?:L"+vertex+r"){2,}Z\s*)+",path_match["path"]):
            raise ValueError("Draw closed polygons with M, L and Z in layer coordinates.")
        node,name=select(root,path_match["layer"],cache,resolver,text)
        if node.tag!=SVG+"g":raise ValueError("Choose a group to draw in.")
        if path_match["name"]:
            if any(el.get("id")==path_match["name"] for el in root.iter()):
                raise ValueError("That layer name is already in use.")
            node=ET.SubElement(node,SVG+"g",{"id":path_match["name"]})
        ET.SubElement(node,SVG+"path",{"fill":path_match["color"],"d":path_match["path"]})
        return {"target":name,"operation":"draw"}
    move=re.fullmatch(r"move (.+?) by "+point,text,re.I)
    stretch=re.fullmatch(r"resize (.+?) to "+num+r"%\s*[×x]\s*"+num+r"% at "+point,text,re.I)
    if move or stretch:
        m=move or stretch
        node,name=select(root,m[1],cache,resolver,text)
        values=[float(v) for v in m.groups()[1:]]
        if any(abs(v)>1e9 for v in values):raise ValueError("Transform exceeds the canvas coordinate range.")
        if move:
            dx,dy=values
            prefix=f"translate({dx:g} {dy:g})"
        else:
            w,h,x,y=values
            if not (0<w<=2000 and 0<h<=2000):raise ValueError("Scale must be in (0,2000]%.")
            prefix=f"translate({x:.12g} {y:.12g}) scale({w/100:.12g} {h/100:.12g}) translate({-x:.12g} {-y:.12g})"
        node.set("transform",(prefix+" "+node.get("transform","")).strip())
        return {"target":name,"operation":"move" if move else "scale"}
    angle=num+r"\s*(?:deg|degrees?|°)"
    pivot=r"(?: at "+point+r")?"
    patterns=[
        ("color",r"(?:recolor|paint|change) (.+?)(?: from (\w+))? to (.+)"),
        ("move",r"(?:move|shift) (.+?) (left|right|up|down) (\d+(?:\.\d+)?)%"),
        ("rotate",r"rotate (.+?) by "+angle+pivot),
        ("skew",r"skew (.+?) ([xy]) by "+angle+pivot),
        ("scale",r"(?:scale|resize) (.+?) to (\d+(?:\.\d+)?)%"),
        ("opacity",r"set (.+?) opacity to (\d+(?:\.\d+)?)%"),
        ("hide",r"hide (.+)"),("show",r"show (.+)")]
    for op,pattern in patterns:
        m=re.fullmatch(pattern,text,re.I)
        if m:break
    else:raise ValueError("unsupported instruction")
    node,name=select(root,m[1],cache,resolver,text)
    result={"target":name,"operation":op}
    if op=="color":result["private_definitions"]=paint(root,node,m[2].lower() if m[2] else None,m[3].strip().lower())
    elif op in ("hide","show"):
        if op=="hide":node.set("display","none")
        elif node.get("display")=="none":node.attrib.pop("display")
        else:raise ValueError("component is already visible")
    elif op=="opacity":
        percent=float(m[2])
        if not 0<=percent<=100:raise ValueError("opacity must be in 0..100")
        node.set("opacity",f"{percent/100:g}")
    else:
        pivot = m.groups()[-2:] if op in ("rotate","skew") and m.groups()[-1] is not None else None
        if pivot is None:
            mapping=parents(root);a=mapping.get(node)
            while a is not root and a is not None:
                if a.get("transform") or a.tag==SVG+"svg":raise ValueError("transformed ancestor requires a local coordinate map")
                a=mapping.get(a)
        if op=="move":
            x,y,w,h=map(float,root.get("viewBox").replace(","," ").split())
            fraction=float(m[3])/100;direction=m[2].lower()
            dx=w*fraction*({"right":1,"left":-1}.get(direction,0))
            dy=h*fraction*({"down":1,"up":-1}.get(direction,0))
            prefix=f"translate({dx:g} {dy:g})"
        else:
            amount=float(m[3] if op=="skew" else m[2])
            if op=="scale" and not 0<amount<=400:raise ValueError("scale must be in (0,400]%")
            if op=="rotate" and not -360<=amount<=360:raise ValueError("rotation must be in -360..360 degrees")
            if op=="skew" and not -90<amount<90:raise ValueError("Skew angle must be between -90 and 90 degrees, exclusive.")
            if pivot is not None:
                cx,cy=map(float,pivot)
                if max(abs(cx),abs(cy))>1e9:raise ValueError("Transform exceeds the canvas coordinate range.")
            else:
                key=("bbox",name)
                box=cache.get(key) if cache is not None else None
                if box is None:
                    box=bounds(root,node)
                    if cache is not None:cache[key]=box
                l,t,r,b=box;cx,cy=(l+r)/2,(t+b)/2
            if op=="rotate":
                prefix=f"rotate({amount:.12g} {cx:.12g} {cy:.12g})"
            else:
                transform=f"skew{m[2].upper()}({amount:.12g})" if op=="skew" else f"scale({amount/100:.12g})"
                prefix=f"translate({cx:.12g} {cy:.12g}) {transform} translate({-cx:.12g} {-cy:.12g})"
        node.set("transform",(prefix+" "+node.get("transform","")).strip())
    return result

class EditSession:
    """Keep a scene's instance index while applying or previewing small edits."""
    def __init__(self, raw, resolver=None):
        self.raw=raw
        self.resolver=resolver
        self.index={}

    def run(self, commands, commit=True):
        root=ET.fromstring(self.raw)
        cache=self.index.copy()
        # Queries before the first geometry change are also useful on the
        # original document when previewing an edit without committing it.
        original_index=cache
        events=[]
        for command in commands:
            event=apply(root,command,cache,self.resolver);events.append(event)
            if event["operation"] in ("draw","move","scale","rotate","skew","text","opacity","hide","show"):
                cache={}
        result=ET.tostring(root,encoding="utf-8")
        if commit:
            self.raw=result
            self.index=cache
        else:self.index=original_index
        return result,events


def execute(raw,commands):
    return EditSession(raw).run(commands)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",type=Path);ap.add_argument("output",type=Path)
    ap.add_argument("command",nargs="+")
    ap.add_argument("--weights",type=Path,help="optional exported embedding and role head for semantic matching")
    args=ap.parse_args()
    resolver=None
    if args.weights:
        from grounding import Ranker
        resolver=Ranker(args.weights)
    data,events=EditSession(args.input.read_bytes(),resolver).run(args.command)
    with args.output.open("xb") as stream:stream.write(data)
    print(events)
