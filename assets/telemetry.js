"use strict";

(() => {
  const element = (id) => document.getElementById(id);
  const NS = "http://www.w3.org/2000/svg";
  const number = (value, digits = 0) => Number.isFinite(value) ? value.toLocaleString("en-US", {maximumFractionDigits: digits}) : "—";
  const formatTime = (timestamp) => new Date(timestamp * 1000).toLocaleTimeString("en-GB", {hour12:false});
  const GiB = 1024 ** 3;
  function svgNode(tag, properties) {
    const node = document.createElementNS(NS, tag);
    for (const [name, value] of Object.entries(properties)) node.setAttribute(name, value);
    return node;
  }
  function chart(id, definitions, unit, separateJobs = false) {
    const host = element(id);
    const svg = svgNode("svg", {viewBox:"0 0 600 70", preserveAspectRatio:"none", role:"img", "aria-label":host.getAttribute("aria-label")});
    for (const y of [1,35,69]) svg.append(svgNode("path", {d:"M0 " + y + "H600", class:"gridline"}));
    const lines = definitions.map(([color, read]) => {
      const line = svgNode("path", {class:color, "vector-effect":"non-scaling-stroke"});
      const point = svgNode("circle", {r:"2", class:color});
      svg.append(line, point);
      return {line, point, read};
    });
    const axis = document.createElement("div"), high = document.createElement("span"), low = document.createElement("span");
    axis.className = "y-axis"; low.textContent = "0"; axis.append(high, low); host.append(axis, svg);
    return (samples, minTime, maxTime, ceiling, interval) => {
      high.textContent = number(ceiling, unit === "GiB" ? 1 : 0);
      for (const {line, point, read} of lines) {
        let d = "", prev, last;
        for (const sample of samples) {
          const value = read(sample);
          if (!Number.isFinite(value)) { prev = null; continue; }
          const x = Math.max(1,Math.min(599,(sample.t-minTime)/(maxTime-minTime)*598+1));
          const y = 69 - Math.max(0,Math.min(1,value/ceiling))*68;
          const broken = !prev || sample.t - prev.t > 2.5*interval || (separateJobs && sample.job_id !== prev.job_id);
          d += (broken ? "M" : "L") + x.toFixed(1) + " " + y.toFixed(1);
          prev = sample; last = {x, y};
        }
        line.setAttribute("d", d);
        point.style.display = last ? "" : "none";
        if (last) { point.setAttribute("cx",last.x); point.setAttribute("cy",last.y); }
      }
    };
  }
  const memory = s => s.gpu_used_bytes == null ? null : s.gpu_used_bytes / GiB;
  const usage = chart("systemChart", [["cpu",s=>s.cpu_pct],["gpu",s=>s.gpu_pct]], "%");
  const resident = chart("memoryChart", [["memory",memory]], "GiB");
  const rate = chart("rateChart", [["rate",s=>s.tok_s]], "tok/s", true);
  const count = chart("countChart", [["total",s=>s.job_id ? s.tokens : null]], "tokens", true);
  const phases = {idle:"Idle",preparing:"Preparing image",prefill:"Encoding / prefill",decoding:"Decoding",cancelling:"Cancelling"};
  function render(payload) {
    const samples = payload.samples;
    if (!Array.isArray(samples) || !samples.length) {
      element("telemetryStatus").textContent = "Waiting for the first telemetry sample…";
      return;
    }
    element("telemetryStatus").textContent = "";
    const last = samples[samples.length-1];
    const interval = Number(payload.interval_seconds) || 1;
    const end = last.t, start = samples.length === 1 ? last.t-interval : samples[0].t;
    usage(samples,start,end,100,interval);
    resident(samples,start,end,Math.max(1,Math.ceil(Math.max(...samples.map(s=>memory(s)??0)))),interval);
    rate(samples,start,end,Math.max(1,Math.ceil(Math.max(...samples.map(s=>s.tok_s??0)))),interval);
    count(samples,start,end,Math.max(1,...samples.map(s=>s.tokens??0)),interval);
    element("cpuNow").textContent = number(last.cpu_pct,1) + "%";
    element("gpuNow").textContent = number(last.gpu_pct,1) + "%";
    element("gpuLabel").textContent = payload.gpu_percent_label || "GPU";
    element("memoryLabel").textContent = payload.gpu_memory_label || "GPU memory in use";
    element("memoryNow").textContent = number(memory(last),2) + " GiB";
    element("rateNow").textContent = number(last.tok_s,1);
    element("countNow").textContent = last.job_id ? number(last.tokens) : "—";
    element("monitorStage").textContent = phases[last.stage] || "Waiting";
    element("monitorPeriod").textContent = "Sampled every " + interval + " s";
    for (const axis of document.querySelectorAll(".time-axis")) {
      axis.firstElementChild.textContent = formatTime(start);
      axis.lastElementChild.textContent = formatTime(end);
    }
  }
  const panel = element("telemetryPanel");
  const storageKey = "unlimited-svg.telemetry-open";
  try {
    if (panel && localStorage.getItem(storageKey) === "false") panel.open = false;
  } catch { /* Storage may be disabled. */ }

  let timer, request;
  const visible = () => (!panel || panel.open) && !document.hidden;
  async function poll() {
    if (!visible() || request) return;
    const controller = new AbortController();
    request = controller;
    try {
      const response = await fetch("/api/telemetry", {cache:"no-store", signal:controller.signal});
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (visible() && !controller.signal.aborted) render(data);
    } catch {
      if (visible() && !controller.signal.aborted) {
        element("telemetryStatus").textContent = "Telemetry unavailable. Reconnecting…";
      }
    } finally {
      if (request === controller) {
        request = null;
        if (visible()) timer = setTimeout(poll, 1000);
      }
    }
  }
  function syncPolling() {
    clearTimeout(timer);
    if (visible()) poll();
    else { request?.abort(); request = null; }
  }
  panel?.addEventListener("toggle", () => {
    try { localStorage.setItem(storageKey, String(panel.open)); } catch { /* Optional preference. */ }
    syncPolling();
  });
  document.addEventListener("visibilitychange", syncPolling);
  syncPolling();
})();
