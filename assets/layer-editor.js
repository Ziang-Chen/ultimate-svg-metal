"use strict";

const layerSelector = ["g","path","rect","circle","ellipse","line","polyline","polygon","text","tspan","use"]
  .map(tag => tag + "[id]").join(",");
const layerChips = new Map();
const hitNodes = new Map();
let selectedLayer = "";
let hoveredLayer = "";
let paintedChip = null;
const colorContext = document.createElement("canvas").getContext("2d", {willReadFrequently:true});

function cssHex(input) {
  const value = input.trim();
  if (!value || /^(?:currentColor|inherit|initial|revert|unset)$/i.test(value) || /var\(/i.test(value) ||
      !CSS.supports("color", value)) return "";
  // Resolve absolute CSS colors in the same sRGB space used by the color picker.
  colorContext.fillStyle = "#010203"; colorContext.fillStyle = value;
  const first = colorContext.fillStyle;
  colorContext.fillStyle = "#040506"; colorContext.fillStyle = value;
  if (colorContext.fillStyle !== first) return "";
  if (/^#[a-f0-9]{6}$/i.test(first)) return first;
  if (/^#[a-f0-9]{8}$/i.test(value)) return value.toLowerCase();
  colorContext.clearRect(0,0,1,1); colorContext.fillRect(0,0,1,1);
  const bytes = [...colorContext.getImageData(0,0,1,1).data];
  if (bytes[3] === 255) bytes.pop();
  return "#" + bytes.map(n => n.toString(16).padStart(2,"0")).join("");
}
function readPaint(command) {
  const m = /^(?:recolor|paint|change)\b\s*(.*?)\s*$/i.exec(command.trim());
  if (!m) return null;
  const parts = /^(.*?)(?:\s+from\s+(\S+))?\s+to(?:\s+(.*))?$/i.exec(m[1]);
  return parts ? {layer:parts[1], from:parts[2], color:parts[3] || ""} : {layer:m[1], color:""};
}
const rangeSpecs = {
  move:   {label:"Distance", min:0, max:100, initial:0, unit:"%"},
  resize: {label:"Scale", min:1, max:400, initial:100, unit:"%"},
  rotate: {label:"Angle", min:-180, max:180, initial:0, unit:"°"},
  skew:   {label:"Skew angle", min:-65, max:65, initial:0, unit:"°"},
  opacity:{label:"Opacity", min:0, max:100, initial:100, unit:"%"}
};
function menuInstruction() {
  const action = byId("editAction").value, layer = byId("editLayer").value;
  if (action === "custom") return editField.value.trim();
  if (action === "text") {
    const old = byId("textTarget").value, next = byId("newText").value;
    return old && next.trim() && !next.includes('"') && old !== next ? 'Replace "' + old + '" with "' + next + '"' : "";
  }
  if (!layer) return "";
  const amount = byId("editAmount").value;
  switch (action) {
    case "recolor": {
      const color = cssHex(byId("paintValue").value);
      return color ? "Recolor " + layer + " to " + color : "";
    }
    case "move": return Number(amount) ? "Move " + layer + " " + byId("editDirection").value + " " + amount + "%" : "";
    case "resize": return Number(amount) !== 100 ? "Resize " + layer + " to " + amount + "%" : "";
    case "rotate": return Number(amount) ? "Rotate " + layer + " by " + amount + " deg" : "";
    case "skew": return Number(amount) ? "Skew " + layer + " " + byId("skewAxis").value + " by " + amount + " deg" : "";
    case "opacity": return "Set " + layer + " opacity to " + amount + "%";
    case "hide": return "Hide " + layer;
    case "show": return "Show " + layer;
    default: return "";
  }
}
function editInstruction() { return editField.value.trim(); }
function writeMenuText() {
  lastAppliedText="";
  if(byId("editAction").value!=="custom") editField.value=menuInstruction();
}
function readTextControls() {
  const text=editInstruction();
  discardDraft(); lastAppliedText="";
  const paint=readPaint(text);
  const verb=text.split(/\s/)[0].toLowerCase();
  const action=paint?"recolor":({move:"move",shift:"move",resize:"resize",scale:"resize",rotate:"rotate",skew:"skew",set:"opacity",hide:"hide",show:"show",replace:"text"}[verb]||"custom");
  byId("editAction").value=action;
  setCanvasMode(action);
  if (action === "skew") {
    const axis = /\s([xy])\s+by\s/i.exec(text);
    if (axis) byId("skewAxis").value = axis[1].toLowerCase();
  }
  const id=[...layerChips.keys()].sort((a,b)=>b.length-a.length).find(id=>
    text.slice(verb.length).trimStart()===id || text.slice(verb.length).trimStart().startsWith(id+" "));
  if (/^(resize|skew|rotate|move) \{/i.test(text)) {
    selectedLayer=""; byId("editLayer").value="";
  }
  if(id){selectedLayer=id;byId("editLayer").value=id;}
  if (paint?.color && cssHex(paint.color)) {
    byId("paintValue").value=paint.color;byId("toolbarColor").value=byId("paintPicker").value=cssHex(paint.color).slice(0,7);
  }
  actionFields(true);
  const amount=text.match(/(-?[\d.]+)(?:%|\s*(?:deg|degrees?|°))(?=\s+at\s+\(|$)/i);
  if(rangeSpecs[action] && amount) byId("editAmount").value=amount[1];
  const direction=text.match(/ (left|right|up|down) [\d.]+%$/i);
  if(action==="move" && direction) byId("editDirection").value=direction[1].toLowerCase();
  const replacement=text.match(/^replace "([^"]+)" with "([^"]+)"$/i);
  if(replacement){byId("textTarget").value=replacement[1];byId("newText").value=replacement[2];}
  actionFields();controls();markLayer();
}
function actionFields(reset = false) {
  const action = byId("editAction").value, spec = rangeSpecs[action];
  const hasLayer = Boolean(selectedLayer);
  byId("editPalette").hidden = action !== "recolor";
  byId("targetControl").hidden = action === "custom" || action === "text";

  byId("textControl").hidden = byId("replacementControl").hidden = action !== "text";
  byId("skewControl").hidden = action !== "skew" || !hasLayer;
  byId("directionControl").hidden = action !== "move" || !hasLayer;
  byId("rangeControl").hidden = !spec || !hasLayer;
  if (spec) {
    const slider = byId("editAmount");
    if (reset) {
      slider.min = spec.min; slider.max = spec.max;
      slider.value = action === "opacity" ? Math.round(Number(hitNodes.get(selectedLayer)?.getAttribute("opacity") ?? 1) * 100) : spec.initial;
    }
    byId("rangeLabel").textContent = spec.label;
    byId("rangeValue").value = slider.value + spec.unit;
    slider.setAttribute("aria-valuetext", slider.value + spec.unit);
  }
}
function chooseLayer(id) {
  if (byId("editFields").disabled || !layerChips.has(id)) return;
  discardDraft();
  selectedLayer = id; byId("editLayer").value = id;
  if (["text","custom"].includes(byId("editAction").value)) byId("editAction").value = "recolor";
  actionFields(true);
  editField.value = menuInstruction() || (byId("editAction").value==="rotate" ? "Rotate "+id+" by 0 deg" : byId("editAction").value+" "+id);
  lastAppliedText=""; showResult(); markLayer();
}
let draft = null, draftEpoch = 0, draftTimer = 0, previewBusy = false;
function discardDraft() {
  ++draftEpoch; clearTimeout(draftTimer); draftTimer = 0;
  if (draft) { revoke(draft.url); draft = null; drawLayerHitMap(); }
}
function queueDraft() {
  actionFields(); writeMenuText(); controls();
  if (!editInstruction()) { discardDraft(); showResult(); return; }
  if (!draftTimer && !previewBusy) draftTimer = setTimeout(renderDraft, 40);
}
async function renderDraft() {
  draftTimer = 0;
  const instruction = editInstruction(), source = editSource, epoch = draftEpoch;
  if (!source || !instruction || editRequest || generating || !rangeSpecs[byId("editAction").value]) return;
  previewBusy = true;
  try {
    const result = await requestEdit(source, instruction);
    if (epoch !== draftEpoch || instruction !== editInstruction()) return;
    const root = parseSVG(result.svg);
    if (!root) throw new Error("Invalid SVG preview.");
    const text = originalCanvas(root,inputFrame);
    if (draft) revoke(draft.url);
    draft = {result, instruction, text, url:svgBlobURL(text)};
    drawLayerHitMap(); showResult(); markLayer();
  } catch (error) {
    if (epoch === draftEpoch && instruction === editInstruction()) {discardDraft();showResult();editStatus(error.message,true);}
  } finally {
    previewBusy = false;
    if (editSource === source && !editRequest && rangeSpecs[byId("editAction").value] && editInstruction() && instruction !== editInstruction() && lastAppliedText !== editInstruction() && !draftTimer) draftTimer=setTimeout(renderDraft,40);
  }
}
// A white target in an otherwise black rendering records its visible coverage,
// including holes, stroke widths, clips and objects painted above it.
const coverageCache = new Map();
let contourTicket = 0, pickTicket = 0, displayedMask = null;
function invalidateCoverage() {
  coverageCache.clear(); ++contourTicket; ++pickTicket; displayedMask = null;
  byId("layerBorder").hidden = true;
}
async function renderCoverage(id, width, height) {
  const root = parseSVG(draft?.text || svgText);
  const node = [...root.querySelectorAll(layerSelector)].find(el =>
    el.id === id && !el.closest("defs,symbol,clipPath,mask,pattern,marker"));
  if (!node) return null;
  function tint(el, white) {
    const old = el.style.filter || el.getAttribute("filter");
    const filter = (old && old !== "none" ? old + " " : "") + "brightness(0)" + (white ? " invert(1)" : "");
    el.style.setProperty("filter",filter,"important");
  }
  tint(node,true);
  for (let branch=node; branch !== root; branch=branch.parentElement) {
    for (const sibling of branch.parentElement.children) {
      if (sibling !== branch && !["defs","style","title","desc","metadata","symbol","clipPath","mask","pattern","marker"].includes(sibling.localName)) tint(sibling,false);
    }
  }
  const scale = Math.min(2.5, Math.max(1, Math.sqrt(2400000 / (width*height))));
  const cssWidth = width, cssHeight = height;
  width=Math.round(width*scale); height=Math.round(height*scale);
  root.setAttribute("width",width); root.setAttribute("height",height);
  const url = svgBlobURL(xmlWriter.serializeToString(root));
  try {
    const img = new Image(); img.src = url; await img.decode();
    const canvas = document.createElement("canvas"); canvas.width=width; canvas.height=height;
    const ctx = canvas.getContext("2d",{willReadFrequently:true});
    ctx.fillStyle = "black"; ctx.fillRect(0,0,width,height); ctx.drawImage(img,0,0,width,height);
    const pixels = ctx.getImageData(0,0,width,height).data;
    const mask = new Uint8Array(width*height);
    for (let i=0;i<mask.length;i++) mask[i] = pixels[i*4];
    const outline = ctx.createImageData(width,height), ink = outline.data;
    const radius = Math.max(1,Math.round(scale));
    for (let y=0;y<height;y++) {
      const up=(y-radius)*width, down=(y+radius)*width;
      for (let x=0;x<width;x++) {
        const i=y*width+x, v=mask[i];
        const l=x>=radius?mask[i-radius]:0, r=x+radius<width?mask[i+radius]:0;
        const t=up>=0?mask[up+x]:0, b=down<mask.length?mask[down+x]:0;
        const edge=Math.max(v,l,r,t,b)-Math.min(v,l,r,t,b);
        if (!edge) continue;
        const k=i*4; ink[k]=77; ink[k+1]=179; ink[k+2]=255;
        ink[k+3]=Math.round(245*Math.sqrt(edge/255));
      }
    }
    return {mask,outline,width,height,cssWidth,cssHeight};
  } finally { revoke(url); }
}
function coverage(id) {
  const frame=byId("layerHit"), w=frame.clientWidth, h=frame.clientHeight;
  if (!hitNodes.has(id) || !w || !h || frame.hidden) return null;
  const key=JSON.stringify([id,w,h]);
  if (!coverageCache.has(key)) {
    if (coverageCache.size >= 4) coverageCache.delete(coverageCache.keys().next().value);
    coverageCache.set(key,renderCoverage(id,w,h).catch(() => null));
  }
  return coverageCache.get(key);
}
async function drawContour(id) {
  const canvas = byId("layerBorder"), pending = coverage(id);
  if (pending && pending === displayedMask && !canvas.hidden) return;
  const ticket=++contourTicket;
  canvas.hidden=true; displayedMask=pending;
  const result=await pending;
  if (!result || ticket !== contourTicket || byId("layerHit").hidden) return;
  canvas.width=result.width; canvas.height=result.height;
  canvas.getContext("2d").putImageData(result.outline,0,0); canvas.hidden=false;
}
async function layerAt(doc,x,y) {
  const ids=new Set();
  for (const el of doc.elementsFromPoint(x,y)) {
    const id=el.closest(layerSelector)?.id;
    if (id && hitNodes.has(id)) ids.add(id);
  }
  for (const id of ids) {
    const result=await coverage(id);
    if (!result) continue;
    const px=Math.floor(x*result.width/result.cssWidth), py=Math.floor(y*result.height/result.cssHeight);
    if (px>=0 && py>=0 && px<result.width && py<result.height && result.mask[py*result.width+px]>5) return id;
  }
  return "";
}
async function pickHover(doc,event) {
  const ticket=++pickTicket;
  const id=await layerAt(doc,event.clientX,event.clientY);
  if (ticket===pickTicket && !canvasGesture) hoverLayer(id);
}
function markLayer() {
  const id = hoveredLayer || selectedLayer;
  const chip = layerChips.get(id);
  if (paintedChip !== chip) {
    paintedChip?.classList.remove("layer-active");
    chip?.classList.add("layer-active");
    paintedChip = chip;
  }
  for (const [name, button] of layerChips) {
    const selected = String(name === selectedLayer);
    if (button.getAttribute("aria-pressed") !== selected) button.setAttribute("aria-pressed", selected);
  }
  if (!canvasGesture) drawContour(id);
  updateCanvasTools();
}
function hoverLayer(id) {
  if (id === hoveredLayer) return;
  hoveredLayer = id; markLayer();
}
function listLayers(names) {
  const chips = document.createDocumentFragment(), options = document.createDocumentFragment();
  layerChips.clear();
  for (const name of new Set(names)) {
    const chip = document.createElement("button");
    chip.type = "button"; chip.className = "layer-chip"; chip.textContent = name;
    chip.onpointerenter = chip.onfocus = () => hoverLayer(name);
    chip.onpointerleave = chip.onblur = () => hoverLayer("");
    chip.onclick = () => chooseLayer(name);
    layerChips.set(name,chip); chips.append(chip); options.append(new Option(name,name));
  }
  byId("layerNames").replaceChildren(chips); byId("editLayer").replaceChildren(new Option("Choose a layer",""),options);
  if (layerChips.has(selectedLayer)) byId("editLayer").value = selectedLayer;
  else selectedLayer = "";
  hoveredLayer = ""; markLayer();
}
function clearLayerEditor() {
  invalidateCoverage();
  selectedLayer = ""; hoveredLayer = ""; layerChips.clear(); hitNodes.clear(); paintedChip = null;
  byId("layerBorder").hidden = true; byId("editPalette").hidden = true;
  byId("editLayer").replaceChildren();
  byId("textTarget").replaceChildren(); byId("newText").value = "";
  byId("editAction").value = "recolor"; actionFields(true);
  byId("layerHit").contentDocument?.body?.replaceChildren();
}
function drawLayerHitMap() {
  const frame = byId("layerHit"), doc = frame.contentDocument;
  if (!svgText || !doc?.body || !doc.querySelector('meta[http-equiv]')) return;
  const svg = doc.importNode(parseSVG(draft?.text || svgText),true);
  svg.style.width = "100%"; svg.style.height = "100%";
  invalidateCoverage(); doc.body.replaceChildren(svg);
  hitNodes.clear();
  for (const node of svg.querySelectorAll(layerSelector)) {
    if (!node.closest("defs,symbol,clipPath,mask,pattern,marker") && layerChips.has(node.id)) hitNodes.set(node.id,node);
  }
  svg.onpointermove = event => { if (!canvasGesture) pickHover(doc,event); };
  svg.onpointerdown = event => beginCanvasDrag(event,svg);
  svg.onpointerleave = () => { ++pickTicket; hoverLayer(""); };
  svg.onclick = event => event.preventDefault();
  markLayer();
}
function setupLayerEditor() {
  const frame = byId("layerHit");
  frame.onload = drawLayerHitMap;
  // The invisible copy provides native SVG hit testing. Scripts and subresource loads stay disabled.
  frame.srcdoc = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; form-action \'none\'; base-uri \'none\'"><style>:root{color-scheme:dark;background:#0d1117}html,body{margin:0;width:100%;height:100%;overflow:hidden}body>svg{display:block;touch-action:none}</style><body></body>';
  new ResizeObserver(markLayer).observe(frame);
  setupCanvasTools();
  byId("editAdjust").ontoggle=markLayer;
  byId("editAction").onchange = () => { discardDraft(); editStatus(""); setCanvasMode(byId("editAction").value); actionFields(true); writeMenuText(); showResult(); };
  byId("editLayer").onchange = () => {
    if (byId("editLayer").value) chooseLayer(byId("editLayer").value);
    else {discardDraft(); selectedLayer = ""; actionFields(); showResult(); markLayer();}
  };
  byId("editAmount").oninput = byId("editDirection").onchange = byId("skewAxis").onchange = queueDraft;
  byId("textTarget").onchange = byId("newText").oninput = () => {writeMenuText(); controls();};
  function changeColor(fromPicker) {
    const value = fromPicker ? byId("paintPicker").value : byId("paintValue").value;
    if (fromPicker) byId("paintValue").value = value;
    const hex = cssHex(value);
    if (hex) byId("toolbarColor").value=byId("paintPicker").value = hex.slice(0,7);
    byId("paintValue").setAttribute("aria-invalid",String(!hex));
    writeMenuText();
    controls();
  }
  for (const [name, value] of Object.entries({Blue:"#2563eb", Teal:"#14b8a6", Green:"#22c55e",
      Yellow:"#facc15", Orange:"#fb923c", Red:"#ef4444", Pink:"#ec4899", Purple:"#a855f7", Black:"#000000", White:"#ffffff"})) {
    const swatch = document.createElement("button");
    swatch.type = "button"; swatch.title = name; swatch.setAttribute("aria-label",name);
    swatch.style.backgroundColor = value;
    swatch.onclick = () => { byId("paintPicker").value = value; changeColor(true); };
    byId("paintSwatches").append(swatch);
  }
  byId("paintPicker").oninput = () => changeColor(true);
  byId("paintValue").oninput = () => changeColor(false);
}
