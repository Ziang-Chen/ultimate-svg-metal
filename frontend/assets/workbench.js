"use strict";

const byId = (id) => document.getElementById(id);
const filePicker = byId("file");
const decodingPanel = byId("decodingPanel");
const decodingForm = byId("decodingForm");
const temperatureField = decodingForm.elements.temperature;
const temperatureRange = byId("temperatureRange");
const tabs = (side) => [...document.querySelectorAll("[data-" + side + "-view]")];
let file = null;
let originalURL = "";
let preparedURL = "";
let preparedPNG = null;
let dimensions = "";
let inputFrame = null;
const resolution = 2048;
let sourceView = "original";
let resultView = "preview";
let preparing = null;
let generating = null;
let revision = 0;
let exampleRequest = 0;
let online = null;
const weightPicker = byId("weightVersion");
let modelState = null;
let switchingTo = "";
let healthRequest = 0;
const editField = byId("editInstruction");
let editRequest = null;
let editSource = "";
const editHistory = [];
let rawText = "";
let svgText = "";
let svgURL = "";
let previewURL = "";
let componentLabel = "";
let streamPreview = null;
let previewTimer = 0;
let lastPreviewAt = 0;
let outputDimensions = "";
let outputInfo = "";
let editedExampleName = "";
let started = 0;
let receivedOutput = false;
let stageLabel = "Submitting";
let completedTokens = 0;
let streamFrame = 0;
let copyTimer = 0;
let decodingCloseTimer = 0;

const prettyBytes = (n) => n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(1) + " KB" : (n / 1048576).toFixed(1) + " MB";
const svgFilename = () => editedExampleName || (file?.name.replace(/\.[^.]+$/, "") || "output") + ".svg";
const revoke = (url) => { if (url) URL.revokeObjectURL(url); };

function notice(text, state = "") {
  const line = byId("statusLine");
  line.hidden = !text;
  line.className = "status-line " + state;
  byId("statusText").textContent = text;
}
function updateDecoding() {
  const fields = decodingForm.elements;
  if (temperatureField.validity.valid) temperatureRange.value = temperatureField.value;
  for (const input of [fields.top_p, fields.repetition_penalty]) {
    input.setCustomValidity(input.value !== "" && input.valueAsNumber <= 0 ? "Enter a number greater than zero." : "");
  }
  byId("decodingSummary").textContent = temperatureField.valueAsNumber === 0
    ? "Greedy decoding" : "Temperature " + (temperatureField.value || "—");
}
function cancelDecodingClose() {
  clearTimeout(decodingCloseTimer);
  decodingPanel.classList.remove("is-closing");
}
async function closeDecodingPanel() {
  if (!decodingPanel.open) return;
  decodingPanel.classList.add("is-closing");
  await Promise.allSettled(decodingForm.getAnimations().map(transition => transition.finished));
  if (!decodingPanel.open || !decodingPanel.classList.contains("is-closing")) return;
  const focusInside = decodingForm.contains(document.activeElement);
  decodingPanel.open = false;
  cancelDecodingClose();
  if (focusInside) decodingPanel.querySelector("summary").focus({preventScroll: true});
}
function generationStats() {
  const elapsed = ((performance.now() - started) / 1000).toFixed(1);
  return (completedTokens ? completedTokens.toLocaleString() + " tokens · " : "") + elapsed + " s elapsed";
}
function controls() {
  const editable = Boolean(editSource) && !generating && !editRequest;
  byId("editFields").disabled = !editable;
  for (const chip of layerChips.values()) chip.disabled = !editable;
  for (const button of byId("editExampleList").children) button.disabled = !editable;
  byId("applyEdit").disabled = !editable || !editInstruction() || lastAppliedText === editInstruction();
  byId("undoEdit").disabled = !editable || !editHistory.length;
  const changingWeights = Boolean(switchingTo) || modelState?.state === "switching";
  weightPicker.disabled = !modelState || changingWeights || Boolean(generating);
  byId("generate").disabled = !preparedPNG || Boolean(generating) || online !== true || changingWeights;
  byId("generate").querySelector("span").textContent = generating ? stageLabel : "Generate SVG";
  byId("cancel").hidden = !generating;
  byId("upload").disabled = Boolean(generating);
  filePicker.disabled = Boolean(generating);
  byId("example").disabled = Boolean(generating);
  byId("upload").title = generating ? "Stop this job before replacing its input." : "Choose an image";
  byId("copy").disabled = !rawText || Boolean(generating);
  byId("download").disabled = !svgURL || Boolean(generating);
}
function markTabs(side, active) {
  for (const button of tabs(side)) {
    button.setAttribute("aria-pressed", String(button.dataset[side + "View"] === active));
  }
}
function showInput() {
  markTabs("input", sourceView);
  const modelView = sourceView === "model";
  const url = modelView ? preparedURL : originalURL;
  const img = byId("inputImage");
  img.style.setProperty("--image-ratio", !modelView && inputFrame ? inputFrame.width / inputFrame.height : 1);
  byId("expandInput").disabled = !url;
  img.hidden = !url;
  if (url && img.getAttribute("src") !== url) img.src = url;
  img.alt = modelView ? "Square model input" : "Original image";
  byId("inputName").textContent = file?.name || "No image selected";
  byId("imageSize").textContent = modelView && preparedURL ? resolution + " × " + resolution : dimensions;
  byId("inputInfo").textContent = generating ? "Stop this job to change the image." : !file ? "Drop or paste an image." : modelView ?
    (preparedPNG ? "RGB · Scaled to fit · Centered on gray" : "Preparing model input…") :
    ((file.type.split("/")[1] || "Image").toUpperCase() + " · " + prettyBytes(file.size) + " · Drop or paste to replace");
}
function showResult() {
  markTabs("output", resultView);
  const codeView = resultView === "code";
  const img = byId("resultImage");
  const code = byId("sourceCode");
  byId("resultCanvas").classList.toggle("code-view", codeView);
  const displayURL = draft?.url || svgURL || previewURL;
  img.alt = !svgURL && previewURL && componentLabel ? componentLabel : "Generated SVG";
  byId("expandResult").disabled = !displayURL;
  img.hidden = codeView || !displayURL;
  byId("layerHit").hidden = codeView || !svgURL || !layerChips.size;
  updateCanvasTools();
  if (byId("layerHit").hidden) byId("layerBorder").hidden = true;
  if (displayURL && img.getAttribute("src") !== displayURL) img.src = displayURL;
  if (inputFrame) img.style.setProperty("--image-ratio", inputFrame.width / inputFrame.height);
  byId("placeholder").hidden = codeView || Boolean(displayURL);
  byId("emptyLabel").textContent = generating ? stageLabel : "Awaiting conversion";
  const snippet = byId("liveSnippet");
  snippet.hidden = !generating || !rawText || codeView;
  if (!snippet.hidden) snippet.textContent = rawText.slice(-150).trim();
  code.hidden = !codeView;
  if (codeView) {
    const follow = code.scrollHeight - code.scrollTop - code.clientHeight < 60;
    code.textContent = svgText || rawText || (generating ? "Waiting for model output…" : "SVG source will appear here.");
    if (follow && generating) code.scrollTop = code.scrollHeight;
  }
  byId("outputSize").textContent = outputDimensions || (previewURL && !componentLabel ? dimensions : "");
  byId("resultName").textContent = svgURL ? svgFilename() : previewURL ? (componentLabel || (generating ? "Drawing…" : "Partial preview")) :
    generating ? stageLabel : rawText ? "Partial source available" : "Awaiting output";
  byId("resultInfo").textContent = draft ? "Preview · Apply edit to save" : generating ? generationStats() :
    (editHistory.length ? "Edited locally · Download SVG to save" : outputInfo || (online === false ? "Load an example to explore a saved SVG." : "Choose an image, then select Generate SVG."));
  controls();
}
function scheduleResult() {
  if (streamFrame) return;
  streamFrame = requestAnimationFrame(() => { streamFrame = 0; showResult(); });
}
const svgBlobURL = source => URL.createObjectURL(new Blob([source], {type: "image/svg+xml"}));

function drawPreview() {
  clearTimeout(previewTimer);
  previewTimer = 0;
  if (!streamPreview || !inputFrame || svgURL) return;
  lastPreviewAt = performance.now();
  const root = streamPreview.snapshot(rawText);
  if (!root) return;
  componentLabel = root.dataset.previewLabel || "";
  if (!componentLabel) attachPen(root);
  const previous = previewURL;
  previewURL = svgBlobURL(componentLabel ? xmlWriter.serializeToString(root) : originalCanvas(root, inputFrame));
  showResult();
  revoke(previous);
}
function schedulePreview() {
  if (previewTimer || !streamPreview || resultView !== "preview") return;
  previewTimer = setTimeout(drawPreview, Math.max(0, 100 - (performance.now() - lastPreviewAt)));
}
function stopPreview() {
  clearTimeout(previewTimer);
  previewTimer = 0;
  streamPreview = null;
}
function clearResult() {
  editRequest?.abort(); editRequest = null;
  editSource = ""; editHistory.length = 0; editField.value = "";
  discardDraft();
  byId("editStatus").textContent = "";
  byId("editLayers").hidden = true;
  lastAppliedText=""; clearLayerEditor();
  byId("layerNames").textContent = "";
  showEditExamples([]);
  completedTokens = 0; receivedOutput = false;
  stopPreview();
  revoke(previewURL); previewURL = "";
  lastPreviewAt = 0;
  revoke(svgURL);
  svgURL = ""; svgText = ""; rawText = ""; outputDimensions = ""; outputInfo = ""; editedExampleName = "";
  byId("resultImage").removeAttribute("src");
  showResult();
}
function installSVG(raw) {
  const start = raw.search(/<svg\b/i);
  const end = raw.toLowerCase().lastIndexOf("</svg>");
  if (start < 0) throw new Error("No SVG found. Check the Source view.");
  const source = end >= start ? raw.slice(start, end + 6) : raw.slice(start).trim();
  const root = parseSVG(source);
  if (!root) {
    throw new Error("The SVG is incomplete or invalid. Open Source to inspect it.");
  }
  discardDraft();
  updateEditGuide(root);
  svgText = originalCanvas(root, inputFrame);
  editSource = source;
  drawLayerHitMap();
  outputDimensions = dimensions;
  stopPreview();
  revoke(svgURL);
  svgURL = svgBlobURL(svgText);
  showResult();
  revoke(previewURL); previewURL = "";
}
function toggleEditGuide(button) {
  const expanded = button.getAttribute("aria-expanded") !== "true";
  button.setAttribute("aria-expanded", String(expanded));
  byId(button.getAttribute("aria-controls")).hidden = !expanded;
}
for (const toggle of document.querySelectorAll(".edit-tools [aria-controls]")) {
  toggle.onclick = () => toggleEditGuide(toggle);
}
function showEditExamples(commands) {
  const list = byId("editExampleList");
  list.replaceChildren();
  byId("editExampleHint").textContent = commands.length ? "Choose an example, then select Apply edit." :
    "Load a drawing with named layers or a unique text label to see examples.";
  for (const command of commands) {
    const button = document.createElement("button");
    button.type = "button"; button.className = "edit-example"; button.textContent = command;
    button.onclick = () => {
      if (byId("editFields").disabled) return;
      applyExample(command);
    };
    list.append(button);
  }
}
function updateEditGuide(root) {
  const layers = [...root.querySelectorAll(layerSelector)].filter(g => !g.closest("defs, symbol, clipPath, mask, pattern, marker"));
  const names = layers.map(g => g.id);
  listLayers(names);
  byId("editLayers").hidden = !names.length;
  const target = layers.find(g => g.id === "rocket-hull") ||
    layers.find(g => g.id !== "background") || layers[0];
  const commands = [];
  if (target) {
    const paintLayer = names.includes("camera-body") && names.includes("background") ? "background" : target.id;
    commands.push("Recolor " + paintLayer + " to " + (paintLayer === "background" ? "blue" : "purple"));
    if (target.getAttribute("display") === "none") {
      commands.push("Show " + target.id);
    } else {
      commands.push("Hide " + target.id);
      commands.push("Set " + target.id + " opacity to " + (target.getAttribute("opacity") === "0.5" ? "80%" : "50%"));
      if (target.parentNode === root) {
        commands.push("Move " + target.id + " right 5%", "Rotate " + target.id + " by 15 deg",
          "Skew " + target.id + " x by 12 deg");
      }
    }
  }
  const labels = [...root.querySelectorAll("text")].filter(el => !el.children.length && !el.closest("defs"))
    .map(el => el.textContent);
  const unique = labels.filter(label => label.trim() && !/["\n\r]/.test(label) &&
    label.length < 160 && labels.indexOf(label) === labels.lastIndexOf(label));
  const textSelect = byId("textTarget"), previous = textSelect.value;
  textSelect.replaceChildren(...unique.map(value => new Option(value,value)));
  if (unique.includes(previous)) textSelect.value = previous;
  byId("editAction").querySelector('[value="text"]').disabled = !unique.length;
  if (byId("editAction").value === "text" && !unique.length) byId("editAction").value = "recolor";
  const label = unique.find(value => value === "Validation accuracy") || unique[0];
  if (label) commands.push('Replace "' + label + '" with "' + (label === "Validation accuracy" ? "Training accuracy" : label + " (revised)") + '"');
  showEditExamples(commands);
  actionFields();
}
function editStatus(message, failed = false) {
  byId("editStatus").textContent = message;
  byId("editStatus").classList.toggle("error", failed);
}
editField.oninput = () => {
  readTextControls();
  if (readPaint(editField.value) || rangeSpecs[byId("editAction").value]) byId("editAdjust").open = true;
  if (rangeSpecs[byId("editAction").value] && /^.+ (?:-?[\d.]+%|-?[\d.]+ deg)$/i.test(editField.value)) {
    if (!draftTimer && !previewBusy) draftTimer=setTimeout(renderDraft,100);
  }
  showResult();
};
function applyExample(command) {
  discardDraft();
  const verb = command.split(" ")[0].toLowerCase();
  const action = {replace:"text",set:"opacity"}[verb] || verb;
  byId("editAction").value = action;
  const layer = [...layerChips.keys()].sort((a,b) => b.length-a.length).find(id => command.includes(" " + id + " ") || command.endsWith(" " + id));
  if (layer && action !== "text") chooseLayer(layer);
  setCanvasMode(action);
  if (action === "skew") byId("skewAxis").value = "x";
  actionFields(true);
  if (action === "recolor") {
    const color = readPaint(command).color;
    byId("paintValue").value = color; byId("paintPicker").value = cssHex(color).slice(0,7);
  } else if (action === "text") {
    const [,old,next] = command.match(/^Replace "([^"]+)" with "([^"]+)"$/);
    byId("textTarget").value = old; byId("newText").value = next;
  } else if (rangeSpecs[action]) {
    byId("editAmount").value = command.match(/(-?[\d.]+)(?:%| deg)$/)[1];
    if (action === "move") byId("editDirection").value = command.split(" ").at(-2);
    queueDraft();
  }
  editField.value=command; byId("editAdjust").open=true; actionFields(); showResult();
}
async function requestEdit(svg, instruction, signal) {
  const response = await fetch("/api/edit", {
    method: "POST", headers: {"Content-Type": "application/json", "X-Unlimited-SVG": "1"},
    body: JSON.stringify({svg, instruction}), signal
  });
  if (!response.ok) throw new Error(await responseError(response));
  return response.json();
}
byId("editForm").onsubmit = async event => {
  event.preventDefault();
  let instruction = editInstruction();
  if (!instruction || !editSource || generating || editRequest || lastAppliedText===instruction) return;
  const controller = new AbortController();
  const paint = readPaint(instruction);
  if (paint?.color && !paint.from) {
    const color = cssHex(paint.color);
    if (!color) { editStatus("Choose a valid CSS color.", true); return; }
    instruction = "Recolor " + paint.layer + " to " + color;
  }
  const source = editSource;
  const cached = draft?.instruction === instruction ? draft.result : null;
  discardDraft();
  editRequest = controller;
  showResult(); editStatus("Applying edit…");
  try {
    const result = cached || await requestEdit(source,instruction,controller.signal);
    if (editRequest !== controller || editSource !== source) return;
    commitCanvasEdit(source, result.svg);
    lastAppliedText=editInstruction(); actionFields();
    editStatus("Applied to " + result.target + ".");
  } catch (error) {
    if (editRequest === controller) editStatus(error.message, true);
  } finally {
    if (editRequest === controller) {
      editRequest = null; showResult();
    }
  }
};
byId("undoEdit").onclick = () => {
  if (generating || editRequest || !editHistory.length) return;
  lastAppliedText=""; editField.value=""; installSVG(editHistory.pop());
  editStatus("Edit undone."); controls();
};
async function responseError(response) {
  try {
    const data = await response.json();
    if (typeof data.detail === "string") return data.detail;
  } catch {}
  return "Request failed (HTTP " + response.status + " ).";
}
async function prepare(savedExample) {
  const ticket = ++revision;
  preparing?.abort();
  const controller = new AbortController();
  preparing = controller;
  revoke(preparedURL); preparedURL = ""; preparedPNG = null; inputFrame = null;
  clearResult(); showInput();
  if (!file) { controls(); return; }
  notice(savedExample ? "" : "Preparing model input…", "busy");
  const data = new FormData();
  data.append("image", file); data.append("resolution", resolution);
  try {
    const resp = await fetch("/api/prepare", {method: "POST", headers: {"X-Unlimited-SVG": "1"}, body: data, signal: controller.signal});
    if (!resp.ok) throw new Error(await responseError(resp));
    const blob = await resp.blob();
    if (ticket !== revision) return;
    const width = Number(resp.headers.get("x-source-width")), height = Number(resp.headers.get("x-source-height"));
    const [left, top, fitWidth, fitHeight] = (resp.headers.get("x-content-box") || "").split(" ").map(Number);
    if (![width, height, fitWidth, fitHeight].every(n => Number.isInteger(n) && n > 0) ||
        ![left, top].every(n => Number.isInteger(n) && n >= 0) || left + fitWidth > resolution || top + fitHeight > resolution) {
      throw new Error("Invalid image dimensions or crop area. Reload the image.");
    }
    inputFrame = {width, height, resolution, left, top, fitWidth, fitHeight};
    preparedPNG = blob; preparedURL = URL.createObjectURL(blob);
    dimensions = width + " × " + height;
    if (savedExample) {
      if (savedExample.editLabel) editedExampleName = savedExample.path.split("/").pop() + ".svg";
      rawText = savedExample.svg; installSVG(rawText);
      outputInfo = savedExample.editLabel || ("Saved M5 run · " + savedExample.precision + " · " + savedExample.run);
    } else { notice("Model input ready.", "ok"); }
  } catch (err) {
    if (ticket === revision && !controller.signal.aborted) notice(err.message, "error");
  } finally {
    if (ticket === revision) { preparing = null; showInput(); showResult(); }
  }
}
async function chooseFile(next, savedExample = null) {
  if (!next) return;
  if (generating) { notice("Stop this job before replacing its input.", "busy"); return; }
  if (next.size > 32 * 1024 * 1024) { notice("The image exceeds 32 MB. Choose a smaller file.", "error"); return; }
  revoke(originalURL);
  file = next; originalURL = URL.createObjectURL(next); dimensions = ""; sourceView = "original"; resultView = "preview";
  byId("example").value = savedExample?.path || "";
  await prepare(savedExample);
}
async function useExample() {
  const picker = byId("example");
  const option = picker.selectedOptions[0];
  if (!option?.value || generating) return;
  const path = option.value;
  const inputPath = option.dataset.input || path;
  const request = ++exampleRequest;
  const ticket = revision;
  try {
    const [png, svg] = await Promise.all([fetch(inputPath + ".png"), fetch(path + ".svg")]);
    if (!png.ok || !svg.ok) throw new Error("The example could not be loaded.");
    const [blob, source] = await Promise.all([png.blob(), svg.text()]);
    if (request !== exampleRequest || revision !== ticket || generating) return;
    const filename = inputPath.split("/").pop() + ".png";
    await chooseFile(new File([blob], filename, {type: "image/png"}), {path, svg: source, run: option.dataset.run, editLabel: option.dataset.edit, precision: option.dataset.precision || "BF16"});
  } catch (err) {
    if (request === exampleRequest && revision === ticket) {
      picker.value = "";
      notice(err.message, "error");
    }
  }
}
async function generate() {
  if (!preparedPNG || generating || switchingTo || online !== true || !modelState?.active) return;
  updateDecoding();
  if (!decodingForm.checkValidity()) {
    cancelDecodingClose();
    decodingPanel.open = true;
    decodingForm.reportValidity();
    return;
  }
  const controller = new AbortController();
  generating = controller; stageLabel = "Submitting"; started = performance.now();
  showInput();
  clearResult();
  streamPreview = new StreamingSVG();
  notice("Submitting to the local GPU…", "busy");
  scheduleQueueRefresh();
  const precision = modelState.active;
  const data = new FormData(decodingForm);
  data.append("precision", precision);
  data.append("image", preparedPNG, file.name);
  data.append("filename", file.name);
  data.append("resolution", resolution);
  const clock = setInterval(scheduleResult, 700);
  try {
    const resp = await fetch("/api/generate", {method: "POST", headers: {"X-Unlimited-SVG": "1"}, body: data, signal: controller.signal});
    if (!resp.ok) throw new Error(await responseError(resp));
    let finished = false;
    let outputLimit;
    for await (const item of records(resp.body)) {
      if (generating !== controller) return;
      if (item.cancelled || item.finish === "cancelled") {
        finished = true;
        completedTokens = item.completion_tokens ?? completedTokens;
        if (rawText && !previewURL) resultView = "code";
        outputInfo = "Stopped · " + generationStats();
        notice("Job cancelled.", "ok");
        break;
      }
      if (item.error) throw new Error(item.error);
      if (item.stage === "queued") {
        stageLabel = "Queued";
        scheduleResult();
        notice("Queued · position " + item.position + " · starts automatically", "busy");
      }
      if (item.stage === "prefill" || item.prompt_tokens) {
        stageLabel = "Encoding";
        scheduleResult();
        outputLimit = item.max_tokens;
        notice("Encoding image and prefilling" + (item.prompt_tokens ? " · " + item.prompt_tokens.toLocaleString() + " input tokens" : "") + "…", "busy");
      }
      if (Number.isFinite(item.completion_tokens)) completedTokens = item.completion_tokens;
      if (item.text) {
        if (!receivedOutput) { receivedOutput = true; stageLabel = "Decoding"; notice("Decoding · live preview and source", "busy"); }
        rawText += item.text; schedulePreview(); scheduleResult();
      }
      if (item.finish) {
        finished = true;
        completedTokens = item.usage?.completion_tokens ?? completedTokens;
        const finalSVG = item.svg ?? rawText;
        if (item.finish === "length" && !finalSVG.includes("</svg>")) {
          throw new Error("Output limit reached (" + (outputLimit ?? completedTokens).toLocaleString("en-US") + " tokens). The partial source is available.");
        }
        installSVG(finalSVG);
        const repairNote = item.usage?.repaired ? " · duplicate attributes repaired" : "";
        const stats = item.usage;
        const rate = Number.isFinite(stats?.decode_tps) ? " · " + stats.decode_tps.toFixed(1) + " tok/s decode" : "";
        const duration = Number.isFinite(stats?.seconds) ? " · " + stats.seconds.toFixed(1) + " s" : "";
        outputInfo = "Generated · " + precision.toUpperCase() + " · " + completedTokens.toLocaleString("en-US") + " tokens" + rate + duration + repairNote;
        notice("SVG ready to preview, copy or download.", "ok");
      }
    }
    if (!finished) throw new Error("Connection closed. Received source is available.");
  } catch (err) {
    if (generating !== controller) return;
    if (rawText && !svgURL) {
      drawPreview();
      if (!previewURL) resultView = "code";
    }
    outputInfo = (controller.signal.aborted ? "Stopped" : "Incomplete") + " · " + generationStats();
    if (controller.signal.aborted) notice("Generation stopped.");
    else notice(err.message, "error");
  } finally {
    clearInterval(clock);
    if (generating === controller) { stopPreview(); generating = null; showInput(); showResult(); scheduleQueueRefresh(); }
  }
}
async function copySource() {
  const text = svgText || rawText;
  if (!text) return;
  try {
    if (window.isSecureContext && navigator.clipboard) await navigator.clipboard.writeText(text);
    else {
      const field = document.createElement("textarea");
      field.value = text; field.style.cssText = "position:fixed;left:-9999px;top:0";
      document.body.append(field); field.select();
      const ok = document.execCommand("copy"); field.remove();
      if (!ok) throw new Error("Select and copy the text in Source.");
    }
    const label = byId("copy").querySelector("span");
    label.textContent = "Copied"; clearTimeout(copyTimer);
    copyTimer = setTimeout(() => { label.textContent = "Copy source"; }, 1600);
  } catch { resultView = "code"; showResult(); notice("Select and copy the text in Source."); }
}
function showModelState() {
  const target = switchingTo || (modelState?.state === "switching" ? modelState.target : "");
  const label = target ? "Loading " + target.toUpperCase() + "…" : online ? "Model online" : "Model offline";
  const badge = byId("health");
  badge.className = "service-state " + (online && !target ? "online" : "offline");
  badge.querySelector("span").textContent = label;
  badge.title = modelState?.error || [modelState?.device, modelState?.active?.toUpperCase(),
    modelState?.busy ? "GPU busy" : label].filter(Boolean).join(" · ");
  weightPicker.value = target || modelState?.active || "";
  controls();
}

async function health() {
  const request = ++healthRequest;
  try {
    const response = await fetch("/api/models", {cache: "no-store"});
    if (!response.ok) throw new Error();
    const state = await response.json();
    if (request !== healthRequest) return;
    modelState = state;
    online = state.state === "ready";
    const options = [new Option("Select weights", "")];
    options[0].disabled = true;
    for (const model of state.models) {
      const label = model.installed ? model.label : model.label + " · not installed";
      const option = new Option(label, model.id);
      option.disabled = !model.installed;
      if (!model.installed) option.title = "Install with bash Run.command install " + model.id;
      options.push(option);
    }
    const signature = options.map(o => [o.value, o.text, o.disabled].join("|")).join("\n");
    if (weightPicker.dataset.signature !== signature) {
      weightPicker.replaceChildren(...options);
      weightPicker.dataset.signature = signature;
    }
  } catch {
    if (request !== healthRequest) return;
    modelState = null;
    online = false;
  }
  showModelState();
}

weightPicker.onchange = async () => {
  const target = weightPicker.value;
  if (!target || switchingTo || (modelState?.state === "ready" && target === modelState.active)) return;
  switchingTo = target;
  showModelState();
  try {
    const response = await fetch("/api/models/" + encodeURIComponent(target), {
      method: "POST", headers: {"X-Unlimited-SVG": "1"}
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || "Could not switch weights.");
    }
    notice("");
  } catch (error) {
    notice(error.message, "error");
  } finally {
    switchingTo = "";
    await health();
  }
};
byId("upload").onclick = () => filePicker.click();
filePicker.onchange = () => { const next = filePicker.files[0]; filePicker.value = ""; chooseFile(next); };
byId("example").onchange = useExample;
byId("generate").onclick = generate;
temperatureRange.oninput = () => { temperatureField.value = temperatureRange.value; };
temperatureField.onkeydown = (event) => {
  if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
  event.preventDefault();
  // Use native decimal stepping for the arrows and allow finer values when typing.
  temperatureField.step = temperatureRange.step;
  if (event.key === "ArrowUp") temperatureField.stepUp();
  else temperatureField.stepDown();
  temperatureField.step = "any";
  temperatureField.dispatchEvent(new Event("input", {bubbles: true}));
};
decodingForm.oninput = updateDecoding;
decodingForm.onreset = () => requestAnimationFrame(updateDecoding);
decodingForm.onsubmit = (event) => { event.preventDefault(); generate(); };
decodingPanel.addEventListener("pointerenter", cancelDecodingClose);
decodingPanel.addEventListener("focusin", cancelDecodingClose);
decodingPanel.addEventListener("pointerleave", (event) => {
  if (event.pointerType !== "mouse" || !decodingPanel.open) return;
  clearTimeout(decodingCloseTimer);
  decodingCloseTimer = setTimeout(closeDecodingPanel, 350);
});
decodingPanel.addEventListener("toggle", () => {
  if (!decodingPanel.open) cancelDecodingClose();
});
window.addEventListener("pageshow", () => {
  cancelDecodingClose();
  decodingPanel.open = false;
  updateDecoding();
});
byId("cancel").onclick = () => generating?.abort();
byId("copy").onclick = copySource;
byId("download").onclick = () => {
  if (!svgURL) return;
  const a = document.createElement("a"); a.href = svgURL; a.download = svgFilename();
  document.body.append(a); a.click(); a.remove();
};
const gifDialog = byId("gifDialog");
const gifMount = byId("gifMount");
function closeGifDialog() {
  gifMount.replaceChildren();
  gifMount.style.removeProperty("height");
  gifDialog.close();
}
byId("gifExport").onclick = () => {
  if (gifDialog.open) return;
  const imageFile = svgURL && !generating ? file : null;
  const svgFile = imageFile ? new File([svgText], svgFilename(), {type: "image/svg+xml"}) : null;
  const frame = document.createElement("iframe");
  frame.title = "GIF replay and export settings";
  frame.setAttribute("sandbox", "allow-scripts allow-downloads");
  frame.src = "/assets/gif-export/index.html";
  frame.addEventListener("load", () => {
    // An isolated frame has an opaque origin. Send the snapshot only to this newly loaded frame.
    frame.contentWindow?.postMessage({type: "demo-gif-input", imageFile, svgFile}, "*");
  }, {once: true});
  gifDialog.showModal();
  gifMount.replaceChildren(frame);
};
byId("gifClose").onclick = closeGifDialog;
gifDialog.addEventListener("cancel", event => { event.preventDefault(); closeGifDialog(); });
window.addEventListener("message", event => {
  if (!gifDialog.open || event.source !== gifMount.firstElementChild?.contentWindow || event.origin !== "null") return;
  if (event.data?.type === "demo-gif-close") closeGifDialog();
  if (event.data?.type === "demo-gif-size" && Number.isFinite(event.data.height)) {
    gifMount.style.height = event.data.height + "px";
  }
});
for (const button of tabs("input")) button.onclick = () => { sourceView = button.dataset.inputView; showInput(); };
for (const button of tabs("output")) button.onclick = () => { resultView = button.dataset.outputView; schedulePreview(); showResult(); };
const drop = byId("dropZone");
document.addEventListener("dragover", (event) => {
  if (!event.dataTransfer?.types.includes("Files")) return;
  event.preventDefault(); drop.classList.add("dragging");
});
document.addEventListener("dragleave", (event) => { if (!event.relatedTarget) drop.classList.remove("dragging"); });
document.addEventListener("drop", (event) => {
  if (!event.dataTransfer?.files.length) return;
  event.preventDefault(); drop.classList.remove("dragging"); chooseFile(event.dataTransfer.files[0]);
});
document.addEventListener("paste", (event) => {
  const item = [...(event.clipboardData?.items || [])].find((i) => i.kind === "file" && i.type.startsWith("image/"));
  if (item) { event.preventDefault(); chooseFile(item.getAsFile()); }
});
setupLayerEditor();
const requestedExample = new URLSearchParams(location.search).get("example");
if (requestedExample) {
  const option = [...byId("example").options].find(item => item.value.split("/").pop() === requestedExample);
  if (option) option.selected = true;
}
health(); useExample();
setInterval(() => { if (!document.hidden) health(); }, 10000);

const imageDialog = byId("imageDialog");
const viewerImage = byId("viewerImage");
const viewerPort = byId("viewerPort");
function setZoom(actual) {
  viewerPort.classList.toggle("actual", actual);
  byId("viewerFit").setAttribute("aria-pressed", String(!actual));
  byId("viewerActual").setAttribute("aria-pressed", String(actual));
  viewerPort.scrollTo(0, 0);
}
function openViewer(side) {
  const source = side === "input" ? byId("inputImage") : byId("resultImage");
  if (!source.getAttribute("src")) return;
  const kind = side === "input" ? (sourceView === "model" ? "Model input" : "Original image") : "SVG output";
  byId("imageDialogTitle").textContent = kind;
  viewerImage.src = source.src;
  viewerImage.alt = kind;
  setZoom(false);
  imageDialog.showModal();
}
byId("expandInput").onclick = () => openViewer("input");
byId("expandResult").onclick = () => openViewer("output");
byId("inputImage").onclick = () => openViewer("input");
byId("resultImage").onclick = () => openViewer("output");
byId("viewerFit").onclick = () => setZoom(false);
byId("viewerActual").onclick = () => setZoom(true);
byId("viewerClose").onclick = () => imageDialog.close();
imageDialog.addEventListener("close", () => viewerImage.removeAttribute("src"));
let pan = null;
viewerPort.addEventListener("pointerdown", event => {
  if (event.button !== 0 || event.pointerType === "touch" || !viewerPort.classList.contains("actual")) return;
  pan = {id:event.pointerId, x:event.clientX, y:event.clientY, left:viewerPort.scrollLeft, top:viewerPort.scrollTop};
  viewerPort.setPointerCapture(event.pointerId);
  viewerPort.classList.add("panning");
});
viewerPort.addEventListener("pointermove", event => {
  if (pan?.id === event.pointerId) viewerPort.scrollTo(pan.left + pan.x - event.clientX, pan.top + pan.y - event.clientY);
});
viewerPort.addEventListener("lostpointercapture", () => { pan = null; viewerPort.classList.remove("panning"); });

const queueRows = new Map();
const pendingCancel = new Set();
const queueChannel = typeof BroadcastChannel === "function" ? new BroadcastChannel("unlimited-svg-queue") : null;
let queueTimer;
let queueRequest = false;
let queueDirty = false;
function scheduleQueueRefresh(delay = 0) {
  clearTimeout(queueTimer);
  queueTimer = setTimeout(refreshQueue, delay);
}
function phaseOf(job) {
  if (job.status === "cancelling" || pendingCancel.has(job.id)) return "Cancelling";
  if (job.status === "queued") return "Queued";
  if (job.phase === "preparing") return "Preparing image";
  if (job.phase === "decoding" || job.tokens > 0) return "Decoding";
  return "Encoding / prefill";
}
async function cancelJob(job) {
  if (pendingCancel.has(job.id)) return;
  pendingCancel.add(job.id);
  const entry = queueRows.get(job.id);
  if (entry) { entry.cancel.disabled = true; entry.phase.textContent = "Cancelling"; }
  try {
    const response = await fetch("/api/jobs/" + encodeURIComponent(job.id) + "/cancel", {
      method:"POST", headers:{"X-Unlimited-SVG":"1"}
    });
    if (!response.ok) throw new Error(await responseError(response));
    byId("queueError").hidden = true;
    queueChannel?.postMessage("changed");
  } catch (error) {
    byId("queueError").hidden = false;
    byId("queueError").textContent = "Could not cancel job: " + error.message;
  } finally { pendingCancel.delete(job.id); scheduleQueueRefresh(); }
}
function updateQueue(jobs) {
  const remaining = new Set(jobs.map(job => job.id));
  for (const [id, entry] of queueRows) {
    if (!remaining.has(id)) { entry.row.remove(); queueRows.delete(id); }
  }
  const tbody = byId("queueRows");
  jobs.forEach((job, index) => {
    let entry = queueRows.get(job.id);
    if (!entry) {
      const row = document.createElement("tr");
      const cells = Array.from({length:6}, () => row.insertCell());
      const cancel = document.createElement("button");
      cancel.type = "button"; cancel.className = "button"; cancel.textContent = "Cancel";
      cancel.onclick = () => cancelJob(job);
      cells[5].appendChild(cancel);
      entry = {row,name:cells[0],phase:cells[1],position:cells[2],tokens:cells[3],elapsed:cells[4],cancel};
      queueRows.set(job.id, entry);
    }
    if (tbody.children[index] !== entry.row) tbody.insertBefore(entry.row, tbody.children[index] || null);
    entry.name.textContent = job.name;
    entry.name.title = job.name;
    entry.phase.textContent = phaseOf(job);
    entry.position.textContent = job.position > 0 ? String(job.position) : "Active";
    entry.tokens.textContent = job.tokens > 0 ? job.tokens.toLocaleString() : "—";
    entry.elapsed.textContent = Math.floor(job.seconds || 0) + " s";
    entry.cancel.setAttribute("aria-label", "Cancel " + job.name);
    entry.cancel.disabled = job.status === "cancelling" || pendingCancel.has(job.id);
  });
  byId("queueWrap").hidden = !jobs.length;
  byId("queueState").hidden = Boolean(jobs.length);
  byId("queueState").textContent = "No active jobs.";
  byId("queueCount").textContent = jobs.length ? jobs.length + (jobs.length === 1 ? " job" : " jobs") : "";
}
async function refreshQueue() {
  if (queueRequest) { queueDirty = true; return; }
  queueRequest = true;
  try {
    const response = await fetch("/api/jobs", {cache:"no-store"});
    if (!response.ok) throw new Error(await responseError(response));
    const {jobs} = await response.json();
    updateQueue(jobs);
  } catch {
    byId("queueState").hidden = false;
    byId("queueState").textContent = "Queue unavailable. Reconnecting…";
    for (const entry of queueRows.values()) entry.cancel.disabled = true;
  } finally {
    queueRequest = false;
    scheduleQueueRefresh(queueDirty ? 0 : document.hidden ? 5000 : 800);
    queueDirty = false;
  }
}
if (queueChannel) queueChannel.onmessage = () => scheduleQueueRefresh();
document.addEventListener("visibilitychange", () => { if (!document.hidden) scheduleQueueRefresh(); });
scheduleQueueRefresh();
