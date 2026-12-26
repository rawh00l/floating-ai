const openOverlayBtn = document.getElementById("openOverlayBtn");
const apiKeyInput = document.getElementById("apiKey");
const saveKeyBtn = document.getElementById("saveKeyBtn");
const modelSelect = document.getElementById("modelSelect");
const transSlider = document.getElementById("transSlider");
const transPct = document.getElementById("transPct");
const statusEl = document.getElementById("status");

function setStatus(msg, isErr = false) {
  statusEl.textContent = msg;
  statusEl.classList.toggle("err", isErr);
}

async function loadModels(apiKey, selectedModel) {
  if (!apiKey) return;
  const res = await chrome.runtime.sendMessage({
    type: "LIST_MODELS",
    apiKey,
    forceRefresh: false
  });
  if (res?.ok && Array.isArray(res.models)) {
    modelSelect.innerHTML = `<option value="auto">auto (latest compatible)</option>`;
    for (const m of res.models) {
      const opt = document.createElement("option");
      opt.value = m;
      opt.textContent = m;
      modelSelect.appendChild(opt);
    }
    modelSelect.value = [...modelSelect.options].some((o) => o.value === selectedModel)
      ? selectedModel
      : "auto";
  }
}

async function init() {
  const stored = await chrome.storage.local.get(["apiKey", "model", "transparency"]);
  const key = stored.apiKey || "";
  const model = stored.model || "auto";
  const trans = typeof stored.transparency === "number" ? stored.transparency : 10;

  apiKeyInput.value = key;
  transSlider.value = String(trans);
  transPct.textContent = `${trans}%`;
  await loadModels(key, model);
}

openOverlayBtn.addEventListener("click", async () => {
  const res = await chrome.runtime.sendMessage({ type: "OPEN_OVERLAY", action: "show" });
  if (res?.ok) {
    window.close();
  } else {
    setStatus(res?.error || "Cannot open overlay on this system page.", true);
  }
});

saveKeyBtn.addEventListener("click", async () => {
  const apiKey = apiKeyInput.value.trim();
  const model = modelSelect.value || "auto";
  await chrome.storage.local.set({ apiKey, model, cachedWorkingModel: "" });
  setStatus("Saved!");
  if (apiKey) await loadModels(apiKey, model);
});

modelSelect.addEventListener("change", async () => {
  await chrome.storage.local.set({ model: modelSelect.value || "auto" });
  setStatus(`Model: ${modelSelect.value}`);
});

transSlider.addEventListener("input", async () => {
  const val = Number(transSlider.value) || 0;
  transPct.textContent = `${val}%`;
  await chrome.storage.local.set({ transparency: val });
});

init();
