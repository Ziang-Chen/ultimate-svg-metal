"use strict";

let canvasGesture = null;
let lastAppliedText = "";
const gripPoints = {nw:[0,0], n:[.5,0], ne:[1,0], e:[1,.5], se:[1,1], s:[.5,1], sw:[0,1], w:[0,.5]};
const transformGrips = {
  rotate: {point:[.5,0], symbol:"↻", label:"Rotate around center", cursor:"grab"},
  skewX: {point:[.5,0], symbol:"↔", label:"Skew horizontally", cursor:"ew-resize"},
  skewY: {point:[1,.5], symbol:"↕", label:"Skew vertically", cursor:"ns-resize"}
};
let canvasMode = "resize";
const rounded = n => Number(n.toFixed(4));

function commitCanvasEdit(source, result) {
  installSVG(result);
  editHistory.push(source);
  if (editHistory.length > 10) editHistory.shift();
}
function setCanvasMode(action) {
  if (!["resize","rotate","skew"].includes(action)) return;
  canvasMode = action;
  updateCanvasTools();
}
function updateCanvasTools() {
  const frame = byId("layerHit"), toolbar = byId("layerToolbar"), handles = byId("scaleHandles");
  const node = hitNodes.get(selectedLayer);
  toolbar.hidden = frame.hidden || !svgURL;
  handles.hidden = !node || toolbar.hidden || Boolean(draft) || Boolean(editRequest);
  if (toolbar.hidden) return;
  byId("toolbarLayer").textContent = node ? selectedLayer : "Select a layer";
  byId("toolbarLayer").title = selectedLayer;
  byId("toolbarUndo").disabled = !editHistory.length || Boolean(editRequest);
  byId("toolbarColor").disabled = !node || Boolean(editRequest);
  for (const button of toolbar.querySelectorAll("[data-mode]")) {
    button.setAttribute("aria-pressed", String(Boolean(node) && button.dataset.mode === canvasMode));
    button.disabled = !node || Boolean(editRequest);
  }
  if (!node) return;
  const rect = node.getBoundingClientRect();
  if (rect.width < 1 || rect.height < 1) handles.hidden = true;
  if (handles.hidden) return;
  const frameRect = frame.getBoundingClientRect(), toolbarRect = toolbar.getBoundingClientRect();
  const clamp = (n, max) => Math.max(4, Math.min(n, max - 4));
  for (const handle of handles.children) {
    const grip = handle.dataset.grip;
    handle.hidden = handle.dataset.mode !== canvasMode;
    if (handle.hidden) continue;
    const [u,v] = transformGrips[grip]?.point || gripPoints[grip];
    let x = rect.left + u * rect.width, y = rect.top + v * rect.height;
    if (grip === "rotate" || grip === "skewX") y -= 19;
    if (grip === "skewY") x += 19;
    x = clamp(x,frame.clientWidth); y = clamp(y,frame.clientHeight);
    // Keep grips accessible when the toolbar overlaps the top of the artwork.
    if (x + frameRect.left < toolbarRect.right + 13 && y + frameRect.top < toolbarRect.bottom + 13) {
      y = toolbarRect.bottom - frameRect.top + 15;
    }
    if (canvasGesture?.grip === grip && canvasGesture.dragging) {
      x = clamp(canvasGesture.pointer.x,frame.clientWidth);
      y = clamp(canvasGesture.pointer.y,frame.clientHeight);
    }
    handle.style.left = (frame.offsetLeft+x)+"px";
    handle.style.top = (frame.offsetTop+y)+"px";
  }
}
function setupCanvasTools() {
  const toolbar = byId("layerToolbar");
  for (const button of toolbar.querySelectorAll("[data-mode]")) {
    button.onclick = () => {
      if (!selectedLayer || editRequest) return;
      discardDraft();
      const mode = button.dataset.mode;
      byId("editAction").value = mode;
      if (mode === "skew") byId("skewAxis").value = "x";
      actionFields(true);
      const commands = {resize:"Resize "+selectedLayer+" to 100%", rotate:"Rotate "+selectedLayer+" by 0 deg",
                        skew:"Skew "+selectedLayer+" x by 0 deg"};
      editField.value = commands[mode];
      lastAppliedText = editField.value;
      setCanvasMode(mode); showResult(); editStatus("");
    };
  }
  byId("toolbarColor").onchange = () => {
    if (!selectedLayer || editRequest) return;
    editField.value="Recolor "+selectedLayer+" to "+byId("toolbarColor").value;
    readTextControls(); byId("editForm").requestSubmit();
  };
  byId("toolbarUndo").onclick = () => byId("undoEdit").click();
  for (const grip of [...Object.keys(gripPoints), ...Object.keys(transformGrips)]) {
    const handle = document.createElement("button"), special = transformGrips[grip];
    handle.type = "button"; handle.dataset.grip = grip; handle.tabIndex = -1;
    handle.dataset.mode = special ? (grip === "rotate" ? "rotate" : "skew") : "resize";
    handle.textContent = special?.symbol || "";
    handle.style.cursor = special?.cursor || grip+"-resize";
    handle.title = special?.label || (grip.length === 2 ? "Scale proportionally" :
      (grip === "e" || grip === "w" ? "Stretch horizontally" : "Stretch vertically"));
    handle.setAttribute("aria-label",special?.label || handle.title+" ("+grip.toUpperCase()+")");
    handle.onpointerdown=event=>beginCanvasDrag(event,handle,grip);
    byId("scaleHandles").append(handle);
  }
}
function beginCanvasDrag(event, surface, grip="") {
  if (event.button!==0 || canvasGesture || editRequest || generating) return;
  const frame=byId("layerHit"), doc=frame.contentDocument;
  const framePoint=e=>{
    const r=frame.getBoundingClientRect();
    return new DOMPoint(e.clientX-(grip?r.left:0),e.clientY-(grip?r.top:0));
  };
  const start=framePoint(event), pointer=event.pointerId;
  const state={id:"",grip,dragging:false,ended:false,pointer:start}, originalText=editField.value;
  canvasGesture=state; ++pickTicket;
  surface.setPointerCapture(pointer);
  let last=start,node,inverse,anchor,oldTransform,command="";
  function preview(p) {
    if (!node || !inverse || (!state.dragging && Math.hypot(p.x-start.x,p.y-start.y)<3)) return;
    state.dragging=true; state.pointer=p;
    const src=start.matrixTransform(inverse), dst=p.matrixTransform(inverse);
    let prefix;
    if (!grip) {
      const dx=rounded(dst.x-src.x), dy=rounded(dst.y-src.y);
      prefix="translate("+dx+" "+dy+")"; command="Move "+state.id+" by ("+dx+", "+dy+")";
    } else if (grip === "rotate") {
      const startAngle = Math.atan2(src.y-anchor.y,src.x-anchor.x);
      const endAngle = Math.atan2(dst.y-anchor.y,dst.x-anchor.x);
      const degrees = rounded(Math.atan2(Math.sin(endAngle-startAngle),Math.cos(endAngle-startAngle))*180/Math.PI);
      prefix = "rotate("+degrees+" "+anchor.x+" "+anchor.y+")";
      command = "Rotate "+state.id+" by "+degrees+" deg at ("+anchor.x+", "+anchor.y+")";
    } else if (grip === "skewX" || grip === "skewY") {
      const horizontal = grip === "skewX";
      const arm = horizontal ? src.y-anchor.y : src.x-anchor.x;
      if (Math.abs(arm) < 1e-6) return;
      const offset = horizontal ? dst.x-src.x : dst.y-src.y;
      const degrees = rounded(Math.max(-65,Math.min(65,Math.atan(offset/arm)*180/Math.PI)));
      prefix = "translate("+anchor.x+" "+anchor.y+") "+grip+"("+degrees+") translate("+(-anchor.x)+" "+(-anchor.y)+")";
      command = "Skew "+state.id+(horizontal ? " x" : " y")+" by "+degrees+" deg at ("+anchor.x+", "+anchor.y+")";
    } else {
      const ratio=(n,d)=>Math.abs(d)<1e-6?1:Math.min(20,Math.max(.02,n/d));
      let sx=grip==="n"||grip==="s"?1:ratio(dst.x-anchor.x,src.x-anchor.x);
      let sy=grip==="e"||grip==="w"?1:ratio(dst.y-anchor.y,src.y-anchor.y);
      if (grip.length===2) {
        const vx=src.x-anchor.x, vy=src.y-anchor.y;
        sx=sy=ratio((dst.x-anchor.x)*vx+(dst.y-anchor.y)*vy,vx*vx+vy*vy);
      }
      const x=rounded(anchor.x),y=rounded(anchor.y),w=rounded(sx*100),h=rounded(sy*100);
      prefix="translate("+x+" "+y+") scale("+w/100+" "+h/100+") translate("+(-x)+" "+(-y)+")";
      command="Resize "+state.id+" to "+w+"% × "+h+"% at ("+x+", "+y+")";
    }
    node.setAttribute("transform",(prefix+" "+oldTransform).trim());
    editField.value=command;
    frame.classList.add("dragging-layer"); byId("resultImage").style.visibility="hidden";
    byId("layerBorder").hidden=true; updateCanvasTools();
  }
  function move(e) { if (e.pointerId===pointer) {last=framePoint(e);preview(last);} }
  function release(e) {
    if (e.pointerId!==pointer) return;
    state.ended=true; last=framePoint(e);
    if (node) finish(false);
  }
  function cancel(){finish(true);}
  function lostCapture(){if(!state.ended) cancel();}
  function escape(e){if(e.key==="Escape") cancel();}
  function finish(cancelled) {
    if (state!==canvasGesture) return;
    if (!cancelled && node) preview(last);
    canvasGesture=null;
    surface.removeEventListener("pointermove",move);surface.removeEventListener("pointerup",release);
    surface.removeEventListener("pointercancel",cancel);surface.removeEventListener("lostpointercapture",lostCapture);doc.removeEventListener("keydown",escape);document.removeEventListener("keydown",escape);
    if(surface.hasPointerCapture(pointer)) surface.releasePointerCapture(pointer);
    frame.classList.remove("dragging-layer"); byId("resultImage").style.visibility="";
    if(state.dragging && node) {
      if(oldTransform) node.setAttribute("transform",oldTransform); else node.removeAttribute("transform");
      if(cancelled) editField.value=originalText;
      readTextControls();
      if(!cancelled) byId("editForm").requestSubmit();
    }
    markLayer();
  }
  surface.addEventListener("pointermove",move);surface.addEventListener("pointerup",release);
  surface.addEventListener("pointercancel",cancel);surface.addEventListener("lostpointercapture",lostCapture);doc.addEventListener("keydown",escape);document.addEventListener("keydown",escape);
  event.preventDefault();
  const candidate = grip ? Promise.resolve(selectedLayer) : layerAt(doc,start.x,start.y);
  candidate.then(id=>{
    if(canvasGesture!==state) return;
    if(!id){finish(true);return;}
    if (!grip) chooseLayer(id);
    state.id=id; node=hitNodes.get(id);
    if(!node){finish(true);return;}
    inverse=node.parentElement.getScreenCTM()?.inverse();
    if(!inverse || !Number.isFinite(inverse.a)){finish(true);return;}
    oldTransform=node.getAttribute("transform")||"";
    if(grip){
      const [u,v] = transformGrips[grip]?.point || gripPoints[grip], r = node.getBoundingClientRect();
      const pivotX = grip === "rotate" ? .5 : 1-u, pivotY = grip === "rotate" ? .5 : 1-v;
      const pivot = new DOMPoint(r.left+pivotX*r.width,r.top+pivotY*r.height).matrixTransform(inverse);
      anchor = new DOMPoint(rounded(pivot.x),rounded(pivot.y));
    }
    if(state.ended) finish(false); else preview(last);
  }).catch(cancel);
}
