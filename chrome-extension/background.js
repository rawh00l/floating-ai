const API_BASE = "https://generativelanguage.googleapis.com/v1beta/models";
const EXCLUDED_KEYWORDS = [
  "embedding",
  "imagen",
  "veo",
  "lyria",
  "tts",
  "native-audio",
  "audio",
  "robotics",
  "computer-use",
  "deep-research",
  "aqa",
  "bisect",
  "image"
];

let cachedModelsByKey = {};
let workingModelByKey = {};

function rankModel(name) {
  const lower = name.toLowerCase();
  const isGemini = lower.startsWith("gemini-") ? 1 : 0;
  const verMatch = lower.match(/gemini-(\d+)(?:\.(\d+))?/);
  const major = verMatch ? parseInt(verMatch[1], 10) : 0;
  const minor = verMatch && verMatch[2] ? parseInt(verMatch[2], 10) : 0;

  let tier = 0;
  if (lower.includes("flash") && !lower.includes("lite")) tier = 3;
  else if (lower.includes("flash-lite") || lower.includes("lite")) tier = 2;
  else if (lower.includes("pro")) tier = 1;

  const isPrerelease =
    lower.includes("exp") ||
    lower.includes("preview") ||
    lower.includes("neon") ||
    /-\d{2}-\d{2}|-\d{4}/.test(lower);
  const notExp = isPrerelease ? 0 : 1;
  const isLatest = lower.includes("latest") ? 1 : 0;

  return [isGemini, tier, major, minor, notExp, isLatest, lower];
}

function compareRankDesc(a, b) {
  const ra = rankModel(a);
  const rb = rankModel(b);
  for (let i = 0; i < ra.length - 1; i++) {
    if (rb[i] !== ra[i]) return rb[i] - ra[i];
  }
  return rb[rb.length - 1].localeCompare(ra[ra.length - 1]);
}

function isModelUnavailable(status, message) {
  if ([404, 500, 502, 503, 504].includes(status)) return true;
  const lower = (message || "").toLowerCase();
  if (status === 429) {
    return lower.includes("limit: 0") || lower.includes("free_tier") || lower.includes("quota");
  }
  return (
    status === 400 &&
    ["not found", "deprecated", "no longer available", "not supported", "unsupported model"].some((h) =>
      lower.includes(h)
    )
  );
}

async function listCompatibleModels(apiKey, forceRefresh = false) {
  const cleanKey = (apiKey || "").trim();
  if (!cleanKey) {
    throw new Error("API key missing. Open Settings (⚙) and save your Gemini API key.");
  }
  const cacheKey = cleanKey.slice(-12);
  if (!forceRefresh && cachedModelsByKey[cacheKey]?.length) {
    return cachedModelsByKey[cacheKey];
  }

  const discovered = [];
  let pageToken = "";
  for (let page = 0; page < 5; page++) {
    const params = new URLSearchParams({ pageSize: "100" });
    if (pageToken) params.set("pageToken", pageToken);
    const resp = await fetch(`${API_BASE}?${params.toString()}`, {
      headers: { "x-goog-api-key": cleanKey }
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data?.error?.message || `HTTP ${resp.status}`);
    }
    for (const m of data.models || []) {
      const methods = m.supportedGenerationMethods || [];
      if (!methods.includes("generateContent")) continue;
      const shortName = String(m.name || "").replace(/^models\//, "").trim();
      if (!shortName) continue;
      const lower = shortName.toLowerCase();
      if (EXCLUDED_KEYWORDS.some((kw) => lower.includes(kw))) continue;
      discovered.push(shortName);
    }
    pageToken = data.nextPageToken || "";
    if (!pageToken) break;
  }

  const sorted = [...new Set(discovered)].sort(compareRankDesc);
  if (!sorted.length) {
    throw new Error("No compatible text models found for this API key.");
  }
  cachedModelsByKey[cacheKey] = sorted;
  return sorted;
}

async function generateOnce(apiKey, modelName, contents, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const url = `${API_BASE}/${encodeURIComponent(modelName)}:generateContent`;
    const resp = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "x-goog-api-key": apiKey
      },
      body: JSON.stringify({ contents }),
      signal: controller.signal
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const msg = data?.error?.message || `HTTP ${resp.status}`;
      const err = new Error(`API Error (${resp.status}): ${msg}`);
      err.status = resp.status;
      throw err;
    }
    const parts = data?.candidates?.[0]?.content?.parts || [];
    const text = parts.map((p) => p.text || "").join("").trim();
    if (!text) {
      throw new Error("Empty response received from model.");
    }
    return text;
  } finally {
    clearTimeout(timer);
  }
}

async function askGeminiWithFallback({ apiKey, model, contents, cachedWorkingModel }) {
  const cleanKey = (apiKey || "").trim();
  if (!cleanKey) {
    throw new Error("API key missing. Click ⚙ Settings and save your API key.");
  }
  const cacheKey = cleanKey.slice(-12);
  const reqModel = (model || "auto").trim();
  const isAuto = !reqModel || ["auto", "latest"].includes(reqModel.toLowerCase());

  let targetModel = reqModel;
  if (isAuto) {
    targetModel =
      workingModelByKey[cacheKey] ||
      (cachedWorkingModel || "").trim() ||
      (await listCompatibleModels(cleanKey))[0];
  }

  const tried = [];
  let lastError = "";
  for (let attempt = 0; attempt < 8; attempt++) {
    tried.push(targetModel);
    const isVerified = workingModelByKey[cacheKey] === targetModel;
    const timeoutMs = !isAuto || isVerified ? 60000 : 7000;
    try {
      const text = await generateOnce(cleanKey, targetModel, contents, timeoutMs);
      workingModelByKey[cacheKey] = targetModel;
      await chrome.storage.local.set({ cachedWorkingModel: targetModel });
      return { text, usedModel: targetModel };
    } catch (err) {
      const status = err.status || 0;
      const isTimeout = err.name === "AbortError";
      lastError = isTimeout ? "Request timed out" : err.message || String(err);

      if (attempt < 7 && (isModelUnavailable(status, lastError) || (isAuto && isTimeout))) {
        if (workingModelByKey[cacheKey] === targetModel) {
          delete workingModelByKey[cacheKey];
        }
        const candidates = await listCompatibleModels(cleanKey, attempt === 0);
        const next = candidates.find((m) => !tried.includes(m));
        if (next) {
          targetModel = next;
          continue;
        }
      }
      throw new Error(lastError);
    }
  }
  throw new Error(`All tried models failed (${tried.join(", ")}): ${lastError}`);
}

async function toggleOverlayOnTab(tabId, action = "toggle") {
  if (!tabId) return;
  await chrome.scripting.executeScript({
    target: { tabId },
    files: ["overlay.js"]
  });
  await chrome.tabs.sendMessage(tabId, { type: "FLOATING_AI_ACTION", action });
}

chrome.commands.onCommand.addListener(async (command) => {
  if (command !== "toggle-floating-overlay") return;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (tab?.id) {
    try {
      await toggleOverlayOnTab(tab.id, "toggle");
    } catch (err) {
      console.warn("Unable to inject overlay on this tab:", err);
    }
  }
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  (async () => {
    try {
      if (msg.type === "OPEN_OVERLAY") {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        if (!tab?.id) throw new Error("No active tab found.");
        await toggleOverlayOnTab(tab.id, msg.action || "show");
        sendResponse({ ok: true });
      } else if (msg.type === "LIST_MODELS") {
        const models = await listCompatibleModels(msg.apiKey, Boolean(msg.forceRefresh));
        sendResponse({ ok: true, models });
      } else if (msg.type === "CAPTURE_TAB") {
        const windowId = sender?.tab?.windowId;
        const dataUrl = await chrome.tabs.captureVisibleTab(windowId, { format: "png" });
        sendResponse({ ok: true, dataUrl });
      } else if (msg.type === "ASK_GEMINI") {
        const res = await askGeminiWithFallback({
          apiKey: msg.apiKey,
          model: msg.model,
          contents: msg.contents,
          cachedWorkingModel: msg.cachedWorkingModel
        });
        sendResponse({ ok: true, ...res });
      } else {
        sendResponse({ ok: false, error: "Unknown message type" });
      }
    } catch (err) {
      sendResponse({ ok: false, error: err.message || String(err) });
    }
  })();
  return true;
});
