(() => {
  if (window.__floatingAiLoaded) return;
  window.__floatingAiLoaded = true;

  const host = document.createElement("div");
  host.id = "__floating_ai_host__";
  host.style.cssText =
    "all: initial; position: fixed; top: 48px; right: 24px; z-index: 2147483647; display: none;";
  document.documentElement.appendChild(host);

  const shadow = host.attachShadow({ mode: "open" });

  const style = document.createElement("style");
  style.textContent = `
    * { box-sizing: border-box; font-family: "Segoe UI", system-ui, -apple-system, sans-serif; }
    .panel {
      width: 400px;
      height: 480px;
      min-width: 300px;
      min-height: 200px;
      max-width: 92vw;
      max-height: 92vh;
      background: #12141a;
      color: #eef1f7;
      border: 1px solid #2a3040;
      border-radius: 10px;
      box-shadow: 0 18px 48px rgba(0, 0, 0, 0.55);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      position: relative;
    }
    .topbar {
      height: 36px;
      flex-shrink: 0;
      background: #181b23;
      display: flex;
      align-items: center;
      padding: 0 8px 0 10px;
      gap: 6px;
      cursor: move;
      user-select: none;
      border-bottom: 1px solid #232836;
    }
    .dot { color: #6366f1; font-size: 11px; flex-shrink: 0; }
    .spacer { flex: 1; }
    .trans-lbl { color: #8b93a7; font-size: 11px; flex-shrink: 0; }
    .trans-val { color: #8b93a7; font-size: 11px; width: 32px; text-align: right; flex-shrink: 0; }
    input[type="range"] {
      width: 72px;
      accent-color: #6366f1;
      cursor: pointer;
    }
    .btn {
      background: #252a37;
      color: #eef1f7;
      border: none;
      border-radius: 5px;
      padding: 4px 8px;
      font-size: 11px;
      cursor: pointer;
      flex-shrink: 0;
    }
    .btn:hover { background: #313849; }
    .btn-ghost { background: transparent; color: #9aa3b8; padding: 3px 6px; }
    .btn-ghost:hover { background: #252a37; color: #eef1f7; }
    .btn-accent { background: #6366f1; color: #fff; font-weight: 600; }
    .btn-accent:hover { background: #7578ff; }
    .btn:disabled { opacity: 0.55; cursor: default; }
    .settings {
      flex-shrink: 0;
      background: #181b23;
      border-bottom: 1px solid #232836;
      padding: 8px 10px;
      display: none;
      flex-direction: column;
      gap: 6px;
    }
    .settings.open { display: flex; }
    .s-row { display: flex; align-items: center; gap: 6px; }
    .s-lbl { color: #8b93a7; font-size: 11px; width: 48px; flex-shrink: 0; }
    .s-input, .s-select {
      flex: 1;
      min-width: 0;
      background: #1c202a;
      color: #eef1f7;
      border: 1px solid #2a3040;
      border-radius: 5px;
      padding: 4px 7px;
      font-size: 12px;
      outline: none;
    }
    .s-input:focus, .s-select:focus { border-color: #6366f1; }
    .chat {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
      padding: 10px 12px;
      font-size: 13px;
      line-height: 1.45;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .chat::-webkit-scrollbar { width: 6px; }
    .chat::-webkit-scrollbar-thumb { background: #2a3040; border-radius: 3px; }
    .msg-lbl-user { color: #93c5fd; font-size: 11px; font-weight: 600; margin-top: 4px; }
    .msg-lbl-ai { color: #6ee7b7; font-size: 11px; font-weight: 600; margin-top: 4px; }
    .msg-body { color: #eef1f7; margin-bottom: 10px; }
    .msg-note { color: #8b93a7; font-size: 12px; margin-bottom: 10px; }
    .msg-err { color: #fca5a5; font-size: 12px; margin-bottom: 10px; }
    .actions {
      flex-shrink: 0;
      display: flex;
      align-items: center;
      gap: 4px;
      padding: 4px 10px 2px;
      border-top: 1px solid #1d2230;
    }
    .status {
      flex: 1;
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      color: #8b93a7;
      font-size: 11px;
    }
    .status.err { color: #fca5a5; }
    .bottom {
      flex-shrink: 0;
      display: flex;
      gap: 6px;
      padding: 4px 14px 10px 10px;
      align-items: stretch;
    }
    .prompt {
      flex: 1;
      min-width: 0;
      height: 44px;
      resize: none;
      background: #1c202a;
      color: #eef1f7;
      border: 1px solid #2a3040;
      border-radius: 6px;
      padding: 6px 8px;
      font-size: 13px;
      outline: none;
    }
    .prompt:focus { border-color: #6366f1; }
    .ask { padding: 0 14px; font-size: 12px; border-radius: 6px; }
    .grip {
      position: absolute;
      right: 2px;
      bottom: 1px;
      color: #64748b;
      font-size: 10px;
      cursor: nwse-resize;
      user-select: none;
      line-height: 1;
    }
  `;

  const panel = document.createElement("div");
  panel.className = "panel";
  panel.innerHTML = `
    <div class="topbar" id="topbar">
      <span class="dot">●</span>
      <span class="spacer"></span>
      <span class="trans-lbl">Trans</span>
      <input type="range" id="transSlider" min="0" max="100" value="10" />
      <span class="trans-val" id="transVal">10%</span>
      <button class="btn" id="settingsBtn" title="Settings">⚙</button>
      <button class="btn" id="hideBtn" title="Single-click Hide">Hide</button>
    </div>
    <div class="settings" id="settingsBox">
      <div class="s-row">
        <span class="s-lbl">API Key</span>
        <input type="password" class="s-input" id="apiKeyInput" placeholder="Paste Gemini API key" />
        <button class="btn btn-accent" id="saveBtn">Save</button>
      </div>
      <div class="s-row">
        <span class="s-lbl">Model</span>
        <select class="s-select" id="modelSelect">
          <option value="auto">auto (latest compatible)</option>
        </select>
      </div>
    </div>
    <div class="chat" id="chatBox"></div>
    <div class="actions">
      <span class="status" id="statusLbl">Ready (Alt+Shift+G)</span>
      <button class="btn btn-ghost" id="areaBtn" title="Select page area for OCR + Answer">Area</button>
      <button class="btn" id="tabBtn" title="Capture visible tab screenshot">Tab</button>
      <button class="btn btn-ghost" id="pageTextBtn" title="Read selected or visible page text">Text</button>
      <button class="btn btn-ghost" id="copyBtn">Copy</button>
      <button class="btn btn-ghost" id="clearBtn">Clear</button>
    </div>
    <div class="bottom">
      <textarea class="prompt" id="promptInput" placeholder="Ask anything... (Enter to send)"></textarea>
      <button class="btn btn-accent ask" id="askBtn">Ask</button>
    </div>
    <span class="grip" id="resizeGrip">◢</span>
  `;

  shadow.appendChild(style);
  shadow.appendChild(panel);

  const $ = (id) => shadow.getElementById(id);
  const topbar = $("topbar");
  const transSlider = $("transSlider");
  const transVal = $("transVal");
  const settingsBtn = $("settingsBtn");
  const settingsBox = $("settingsBox");
  const hideBtn = $("hideBtn");
  const apiKeyInput = $("apiKeyInput");
  const saveBtn = $("saveBtn");
  const modelSelect = $("modelSelect");
  const chatBox = $("chatBox");
  const statusLbl = $("statusLbl");
  const areaBtn = $("areaBtn");
  const tabBtn = $("tabBtn");
  const pageTextBtn = $("pageTextBtn");
  const copyBtn = $("copyBtn");
  const clearBtn = $("clearBtn");
  const promptInput = $("promptInput");
  const askBtn = $("askBtn");
  const resizeGrip = $("resizeGrip");

  let state = {
    apiKey: "",
    model: "auto",
    transparency: 10,
    cachedWorkingModel: ""
  };
  let lastVisibleTransparency = 10;
  let lastReply = "";
  let busy = false;
  let history = [];

  function setStatus(text, isErr = false) {
    statusLbl.textContent = text;
    statusLbl.classList.toggle("err", isErr);
  }

  function appendMsg(label, text, cls = "msg-body", labelCls = "msg-lbl-user") {
    if (label) {
      const l = document.createElement("div");
      l.className = labelCls;
      l.textContent = label;
      chatBox.appendChild(l);
    }
    const b = document.createElement("div");
    b.className = cls;
    b.textContent = text;
    chatBox.appendChild(b);
    chatBox.scrollTop = chatBox.scrollHeight;
  }

  function applyTransparency(pct, save = true) {
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    panel.style.opacity = String(Math.max(0, Math.min(1, 1 - clamped / 100)));
    transSlider.value = String(clamped);
    transVal.textContent = `${clamped}%`;
    if (clamped < 95) lastVisibleTransparency = clamped;
    state.transparency = clamped;
    if (save) {
      chrome.storage.local.set({ transparency: clamped });
    }
  }

  function showOverlay() {
    if (state.transparency >= 98) {
      applyTransparency(lastVisibleTransparency < 95 ? lastVisibleTransparency : 10, true);
    }
    host.style.display = "block";
    promptInput.focus();
  }

  function hideOverlay() {
    host.style.display = "none";
  }

  function toggleOverlay() {
    const visible = host.style.display !== "none";
    if (visible && state.transparency >= 98) {
      showOverlay();
    } else if (visible) {
      hideOverlay();
    } else {
      showOverlay();
    }
  }

  async function refreshModels(force = false) {
    if (!state.apiKey) return;
    const res = await chrome.runtime.sendMessage({
      type: "LIST_MODELS",
      apiKey: state.apiKey,
      forceRefresh: force
    });
    if (res?.ok && Array.isArray(res.models)) {
      const current = state.model || "auto";
      modelSelect.innerHTML = `<option value="auto">auto (latest compatible)</option>`;
      for (const m of res.models) {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = m;
        modelSelect.appendChild(opt);
      }
      modelSelect.value = [...modelSelect.options].some((o) => o.value === current) ? current : "auto";
    }
  }

  async function loadSavedState() {
    const stored = await chrome.storage.local.get([
      "apiKey",
      "model",
      "transparency",
      "cachedWorkingModel"
    ]);
    state.apiKey = stored.apiKey || "";
    state.model = stored.model || "auto";
    state.transparency = typeof stored.transparency === "number" ? stored.transparency : 10;
    state.cachedWorkingModel = stored.cachedWorkingModel || "";

    apiKeyInput.value = state.apiKey;
    applyTransparency(state.transparency, false);
    if (!state.apiKey) {
      settingsBox.classList.add("open");
      appendMsg("", "Paste your Gemini API key above and click Save.", "msg-note");
    } else {
      refreshModels(false);
    }
  }

  function setBusy(val) {
    busy = val;
    askBtn.disabled = val;
    tabBtn.disabled = val;
    areaBtn.disabled = val;
    pageTextBtn.disabled = val;
    askBtn.textContent = val ? "..." : "Ask";
  }

  async function callModel(contents) {
    const res = await chrome.runtime.sendMessage({
      type: "ASK_GEMINI",
      apiKey: state.apiKey,
      model: state.model,
      cachedWorkingModel: state.cachedWorkingModel,
      contents
    });
    if (!res?.ok) {
      throw new Error(res?.error || "Request failed.");
    }
    state.cachedWorkingModel = res.usedModel;
    return res;
  }

  async function sendPrompt(promptText, displayText = null) {
    if (busy || !promptText.trim()) return;
    setBusy(true);
    setStatus("Thinking...");
    appendMsg("You", displayText || promptText, "msg-body", "msg-lbl-user");
    const nextHistory = history.concat([{ role: "user", parts: [{ text: promptText }] }]);
    try {
      const res = await callModel(nextHistory);
      lastReply = res.text;
      history = nextHistory.concat([{ role: "model", parts: [{ text: res.text }] }]).slice(-8);
      appendMsg("Answer", res.text, "msg-body", "msg-lbl-ai");
      setStatus(`Ready • ${res.usedModel}`);
    } catch (err) {
      appendMsg("", err.message, "msg-err");
      setStatus("Error", true);
    } finally {
      setBusy(false);
    }
  }

  async function captureTabCleanly() {
    const prevDisplay = host.style.display;
    host.style.display = "none";
    await new Promise((r) => setTimeout(r, 70));
    try {
      const res = await chrome.runtime.sendMessage({ type: "CAPTURE_TAB" });
      if (!res?.ok || !res.dataUrl) {
        throw new Error(res?.error || "Could not capture tab.");
      }
      return res.dataUrl;
    } finally {
      host.style.display = prevDisplay;
    }
  }

  async function cropDataUrl(dataUrl, rect) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => {
        const scaleX = img.width / window.innerWidth;
        const scaleY = img.height / window.innerHeight;
        const sx = Math.max(0, Math.round(rect.x * scaleX));
        const sy = Math.max(0, Math.round(rect.y * scaleY));
        const sw = Math.max(1, Math.min(img.width - sx, Math.round(rect.w * scaleX)));
        const sh = Math.max(1, Math.min(img.height - sy, Math.round(rect.h * scaleY)));
        const canvas = document.createElement("canvas");
        canvas.width = sw;
        canvas.height = sh;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, sx, sy, sw, sh, 0, 0, sw, sh);
        const cropped = canvas.toDataURL("image/png");
        resolve(cropped.split(",")[1]);
      };
      img.onerror = () => reject(new Error("Failed to crop captured image."));
      img.src = dataUrl;
    });
  }

  async function runImageOcrThenAnswer(base64Png, label) {
    if (busy) return;
    setBusy(true);
    setStatus("OCR extracting text...");
    try {
      const ocrPrompt =
        "Extract ALL visible text from this image verbatim as plain text. " +
        "Preserve questions, options, numbers, tables, and code accurately. Output only the extracted text.";
      const ocrRes = await callModel([
        {
          role: "user",
          parts: [
            { text: ocrPrompt },
            { inline_data: { mime_type: "image/png", data: base64Png } }
          ]
        }
      ]);
      const extracted = ocrRes.text.trim();
      appendMsg(`OCR Input (${label})`, extracted, "msg-note", "msg-lbl-user");
      setStatus("Answer worker running...");
      const ansPrompt =
        "Read the following text extracted from the user's screen. " +
        "If it contains a question, MCQ, coding problem, or error, give the direct, accurate answer concisely. " +
        "Otherwise summarize the key points clearly:\n\n" +
        extracted;
      const ansRes = await callModel([{ role: "user", parts: [{ text: ansPrompt }] }]);
      lastReply = ansRes.text;
      history = history
        .concat([
          { role: "user", parts: [{ text: extracted }] },
          { role: "model", parts: [{ text: ansRes.text }] }
        ])
        .slice(-8);
      appendMsg("Answer", ansRes.text, "msg-body", "msg-lbl-ai");
      setStatus(`Ready • ${ansRes.usedModel}`);
    } catch (err) {
      appendMsg("", err.message, "msg-err");
      setStatus("Error", true);
    } finally {
      setBusy(false);
    }
  }

  function startAreaSelection() {
    if (busy) return;
    host.style.display = "none";

    const picker = document.createElement("div");
    picker.style.cssText =
      "position:fixed;inset:0;z-index:2147483647;background:rgba(9,11,16,0.3);cursor:crosshair;";
    const hint = document.createElement("div");
    hint.textContent = "Drag to select page area • Esc to cancel";
    hint.style.cssText =
      "position:fixed;top:16px;left:50%;transform:translateX(-50%);background:#181b23;color:#eef1f7;border:1px solid #6366f1;padding:6px 14px;border-radius:6px;font:600 12px Segoe UI,sans-serif;";
    const box = document.createElement("div");
    box.style.cssText =
      "position:fixed;border:2px solid #818cf8;background:rgba(99,102,241,0.16);display:none;pointer-events:none;";
    picker.appendChild(hint);
    picker.appendChild(box);
    document.documentElement.appendChild(picker);

    let sx = 0;
    let sy = 0;
    let dragging = false;

    const cleanup = () => {
      window.removeEventListener("keydown", onEsc);
      picker.remove();
      host.style.display = "block";
    };
    const onEsc = (e) => {
      if (e.key === "Escape") cleanup();
    };
    window.addEventListener("keydown", onEsc);

    picker.addEventListener("mousedown", (e) => {
      dragging = true;
      sx = e.clientX;
      sy = e.clientY;
      box.style.display = "block";
      box.style.left = `${sx}px`;
      box.style.top = `${sy}px`;
      box.style.width = "0px";
      box.style.height = "0px";
    });
    picker.addEventListener("mousemove", (e) => {
      if (!dragging) return;
      const x = Math.min(sx, e.clientX);
      const y = Math.min(sy, e.clientY);
      const w = Math.abs(e.clientX - sx);
      const h = Math.abs(e.clientY - sy);
      box.style.left = `${x}px`;
      box.style.top = `${y}px`;
      box.style.width = `${w}px`;
      box.style.height = `${h}px`;
    });
    picker.addEventListener("mouseup", async (e) => {
      if (!dragging) return;
      dragging = false;
      const rect = {
        x: Math.min(sx, e.clientX),
        y: Math.min(sy, e.clientY),
        w: Math.abs(e.clientX - sx),
        h: Math.abs(e.clientY - sy)
      };
      picker.remove();
      window.removeEventListener("keydown", onEsc);
      if (rect.w < 20 || rect.h < 20) {
        host.style.display = "block";
        setStatus("Selection too small — cancelled");
        return;
      }
      try {
        const res = await chrome.runtime.sendMessage({ type: "CAPTURE_TAB" });
        host.style.display = "block";
        if (!res?.ok || !res.dataUrl) throw new Error(res?.error || "Tab capture failed.");
        const croppedB64 = await cropDataUrl(res.dataUrl, rect);
        await runImageOcrThenAnswer(croppedB64, `Area ${rect.w}x${rect.h}`);
      } catch (err) {
        host.style.display = "block";
        appendMsg("", err.message, "msg-err");
        setStatus("Error", true);
      }
    });
  }

  // Dragging panel
  let dragStart = null;
  topbar.addEventListener("mousedown", (e) => {
    if (["INPUT", "BUTTON"].includes(e.target.tagName)) return;
    const rect = host.getBoundingClientRect();
    host.style.left = `${rect.left}px`;
    host.style.top = `${rect.top}px`;
    host.style.right = "auto";
    dragStart = { dx: e.clientX - rect.left, dy: e.clientY - rect.top };
  });
  window.addEventListener("mousemove", (e) => {
    if (!dragStart) return;
    host.style.left = `${Math.max(0, Math.min(window.innerWidth - 120, e.clientX - dragStart.dx))}px`;
    host.style.top = `${Math.max(0, Math.min(window.innerHeight - 60, e.clientY - dragStart.dy))}px`;
  });
  window.addEventListener("mouseup", () => {
    dragStart = null;
  });

  // Resizing panel
  let resizeStart = null;
  resizeGrip.addEventListener("mousedown", (e) => {
    e.stopPropagation();
    const r = panel.getBoundingClientRect();
    resizeStart = { sx: e.clientX, sy: e.clientY, w: r.width, h: r.height };
  });
  window.addEventListener("mousemove", (e) => {
    if (!resizeStart) return;
    panel.style.width = `${Math.max(300, resizeStart.w + (e.clientX - resizeStart.sx))}px`;
    panel.style.height = `${Math.max(200, resizeStart.h + (e.clientY - resizeStart.sy))}px`;
  });
  window.addEventListener("mouseup", () => {
    resizeStart = null;
  });

  // Controls
  transSlider.addEventListener("input", (e) => applyTransparency(e.target.value, true));
  hideBtn.addEventListener("click", hideOverlay);
  settingsBtn.addEventListener("click", () => {
    settingsBox.classList.toggle("open");
    if (settingsBox.classList.contains("open") && state.apiKey) refreshModels(false);
  });

  saveBtn.addEventListener("click", async () => {
    const newKey = apiKeyInput.value.trim();
    const newModel = modelSelect.value || "auto";
    const keyChanged = newKey !== state.apiKey;
    state.apiKey = newKey;
    state.model = newModel;
    if (keyChanged) state.cachedWorkingModel = "";
    await chrome.storage.local.set({
      apiKey: newKey,
      model: newModel,
      cachedWorkingModel: state.cachedWorkingModel
    });
    setStatus("Settings saved!");
    if (newKey) {
      await refreshModels(true);
      settingsBox.classList.remove("open");
    }
    promptInput.focus();
  });

  askBtn.addEventListener("click", () => {
    const text = promptInput.value.trim();
    if (!text) return;
    promptInput.value = "";
    sendPrompt(text);
  });
  promptInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      askBtn.click();
    }
  });

  tabBtn.addEventListener("click", async () => {
    if (busy) return;
    try {
      const dataUrl = await captureTabCleanly();
      await runImageOcrThenAnswer(dataUrl.split(",")[1], "Visible Tab");
    } catch (err) {
      appendMsg("", err.message, "msg-err");
      setStatus("Error", true);
    }
  });

  areaBtn.addEventListener("click", startAreaSelection);

  pageTextBtn.addEventListener("click", () => {
    const selected = window.getSelection()?.toString().trim();
    const content = (selected || document.body?.innerText || "").trim().slice(0, 12000);
    if (!content) {
      setStatus("No readable text found on page.", true);
      return;
    }
    const prompt =
      "Read this webpage text. If it contains a question/problem/MCQ, provide the direct answer concisely; otherwise summarize key points:\n\n" +
      content;
    sendPrompt(prompt, selected ? `[Selected Text]\n${selected.slice(0, 280)}` : "[Page Text]");
  });

  copyBtn.addEventListener("click", async () => {
    if (!lastReply) return setStatus("Nothing to copy yet.");
    await navigator.clipboard.writeText(lastReply);
    setStatus("Answer copied!");
  });

  clearBtn.addEventListener("click", () => {
    history = [];
    lastReply = "";
    chatBox.innerHTML = "";
    setStatus("Cleared.");
  });

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg?.type !== "FLOATING_AI_ACTION") return;
    if (msg.action === "show") showOverlay();
    else if (msg.action === "hide") hideOverlay();
    else toggleOverlay();
  });

  loadSavedState();
})();
