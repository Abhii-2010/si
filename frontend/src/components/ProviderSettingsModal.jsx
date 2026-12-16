import { useState } from "react";

export default function ProviderSettingsModal({
  open,
  onClose,
  apiBase = "",
  connectivity = null,
  telemetry = null,
  activeModel = "",
  activeProvider = "",
  operationMode,
  setOperationMode,
  privacyPolicy = "strict",
  setPrivacyPolicy,
  preferredProvider,
  setPreferredProvider,
  localModel,
  setLocalModel,
  cloudModel,
  setCloudModel,
  ollamaBaseUrl,
  setOllamaBaseUrl,
  openaiCompatUrl,
  setOpenaiCompatUrl,
  openaiCompatModel,
  setOpenaiCompatModel,
  hasServerKey,
  voiceId,
  setVoiceId,
  voiceSpeed,
  setVoiceSpeed,
  voicePresets = [],
  recognitionLanguage,
  setRecognitionLanguage,
  responseLanguage,
  setResponseLanguage,
  voiceLanguage,
  setVoiceLanguage,
  sttEngine,
  setSttEngine,
  voiceMode,
  setVoiceMode,
  whisperReady = false,
  piperReady = { english: false, hindi: false },
  onTestVoice,
  onSaved,
}) {
  const [tab, setTab] = useState("providers");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [compatKeyInput, setCompatKeyInput] = useState("");
  const [testResult, setTestResult] = useState(null);
  const [testing, setTesting] = useState("");
  const [saving, setSaving] = useState(false);

  if (!open) return null;

  const installedModels = connectivity?.installed_models || [];
  const loadedModels = connectivity?.loaded_models || [];
  const gpu = connectivity?.gpu;

  const runTest = async (provider) => {
    setTesting(provider);
    setTestResult(null);
    try {
      const res = await fetch(`${apiBase}/api/providers/test`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          provider,
          api_key: apiKeyInput.trim() || undefined,
          ollama_base_url: ollamaBaseUrl.trim(),
          openai_compat_url: openaiCompatUrl.trim(),
          openai_compat_model: openaiCompatModel.trim(),
          openai_compat_key: compatKeyInput.trim() || undefined,
        }),
      });
      const data = await res.json();
      setTestResult(data);
      if (onSaved) await onSaved();
    } catch (err) {
      setTestResult({ ok: false, provider, error: String(err) });
    } finally {
      setTesting("");
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await fetch(`${apiBase}/api/config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          api_key: apiKeyInput.trim(),
          operation_mode: operationMode,
          privacy_policy: privacyPolicy,
          preferred_provider: preferredProvider,
          ollama_base_url: ollamaBaseUrl.trim(),
          local_model: localModel,
          cloud_model: cloudModel,
          preferred_model: cloudModel,
          openai_compat_url: openaiCompatUrl.trim(),
          openai_compat_model: openaiCompatModel.trim(),
          openai_compat_key: compatKeyInput.trim(),
          voice_id: voiceId,
          voice_speed: voiceSpeed,
          recognition_language: recognitionLanguage,
          response_language: responseLanguage,
          voice_language: voiceLanguage,
          stt_engine: sttEngine,
        }),
      });
      if (res.ok) {
        setApiKeyInput("");
        setCompatKeyInput("");
        if (onSaved) await onSaved();
        onClose();
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="si-modal-backdrop" onClick={onClose}>
      <div className="si-modal-content si-provider-modal" onClick={(e) => e.stopPropagation()}>
        <div className="si-modal-header">
          <h3>HYBRID AI &amp; OPERATOR SETTINGS</h3>
          <button type="button" className="si-close-btn" onClick={onClose}>
            ✕
          </button>
        </div>

        {/* Live Connectivity & Hardware Banner */}
        <div className="si-status-strip">
          <span className={`si-conn-pill ${connectivity?.internet_online ? "ok" : "err"}`}>
            {connectivity?.internet_online ? "● INTERNET ONLINE" : "○ OFFLINE"}
          </span>
          <span className={`si-conn-pill ${connectivity?.ollama_online ? "ok" : "err"}`}>
            {connectivity?.ollama_online ? "● OLLAMA READY" : "○ OLLAMA DOWN"}
          </span>
          <span className={`si-conn-pill ${connectivity?.gemini_available ? "ok" : "warn"}`}>
            {connectivity?.gemini_available ? "● GEMINI READY" : `○ GEMINI (${(connectivity?.gemini_status || "off").toUpperCase()})`}
          </span>
          <span className="si-conn-pill neutral">
            ACTIVE: {(activeProvider || "auto").toUpperCase()} / {(activeModel || "qwen3:4b").toUpperCase()}
          </span>
        </div>

        {(telemetry || gpu) && (
          <div className="si-hw-mini-bar">
            {telemetry && (
              <span>CPU: <strong>{telemetry.cpu_percent}%</strong> · RAM: <strong>{telemetry.memory_percent}%</strong></span>
            )}
            {gpu && (
              <span>
                GPU ({gpu.name}): <strong>{gpu.util_percent}%</strong> · VRAM: <strong>{gpu.vram_used_mb}/{gpu.vram_total_mb} MB</strong>
              </span>
            )}
          </div>
        )}

        <div className="si-modal-tabs">
          <button type="button" className={`si-drawer-tab ${tab === "providers" ? "active" : ""}`} onClick={() => setTab("providers")}>
            AI PROVIDERS &amp; ROUTING
          </button>
          <button type="button" className={`si-drawer-tab ${tab === "models" ? "active" : ""}`} onClick={() => setTab("models")}>
            INSTALLED MODELS ({installedModels.length})
          </button>
          <button type="button" className={`si-drawer-tab ${tab === "voice" ? "active" : ""}`} onClick={() => setTab("voice")}>
            LANGUAGE &amp; VOICE
          </button>
        </div>

        <form onSubmit={handleSave} className="si-settings-form">
          {tab === "providers" && (
            <div className="si-modal-scroll">
              <div className="si-grid-2">
                <label>
                  OPERATION MODE:
                  <select value={operationMode} onChange={(e) => setOperationMode(e.target.value)} className="si-modal-select">
                    <option value="automatic">Automatic (Gemini Online · Ollama Offline)</option>
                    <option value="local">Local Only (100% Offline Qwen)</option>
                    <option value="cloud">Cloud Preferred (Gemini + Local Fallback)</option>
                  </select>
                </label>

                <label>
                  PREFERRED PROVIDER:
                  <select value={preferredProvider} onChange={(e) => setPreferredProvider(e.target.value)} className="si-modal-select">
                    <option value="auto">Smart Router (Auto Select)</option>
                    <option value="ollama">Ollama Local (Qwen)</option>
                    <option value="gemini">Google Gemini Cloud</option>
                    <option value="openai_compat">Custom OpenAI-Compatible</option>
                  </select>
                </label>
              </div>

              <label>
                PRIVACY &amp; DATA ROUTING POLICY:
                <select
                  value={privacyPolicy}
                  onChange={(e) => setPrivacyPolicy?.(e.target.value)}
                  className="si-modal-select"
                >
                  <option value="strict">Strict — Block cloud on sensitive/local-only prompts</option>
                  <option value="balanced">Balanced — Local-only prompts never leave PC</option>
                  <option value="local_only">Local Only — Enforce offline Ollama/Qwen for all requests</option>
                </select>
              </label>

              <div className="si-provider-box">
                <div className="si-provider-box-head">
                  <strong>LOCAL OLLAMA / QWEN</strong>
                  <button
                    type="button"
                    className="si-mini-btn active"
                    disabled={testing === "ollama"}
                    onClick={() => runTest("ollama")}
                  >
                    {testing === "ollama" ? "TESTING..." : "TEST OLLAMA"}
                  </button>
                </div>
                <div className="si-grid-2">
                  <label>
                    OLLAMA BASE URL:
                    <input
                      type="text"
                      value={ollamaBaseUrl}
                      onChange={(e) => setOllamaBaseUrl(e.target.value)}
                      placeholder="http://127.0.0.1:11434/v1"
                      className="si-modal-input"
                    />
                  </label>
                  <label>
                    LOCAL MODEL:
                    <select value={localModel} onChange={(e) => setLocalModel(e.target.value)} className="si-modal-select">
                      <option value="auto">Auto (Prefer Loaded / Qwen3)</option>
                      {installedModels.map((m) => (
                        <option key={m.name} value={m.name}>
                          {m.name} ({m.size_gb} GB)
                        </option>
                      ))}
                      {!installedModels.some((m) => m.name === localModel) && localModel !== "auto" && (
                        <option value={localModel}>{localModel}</option>
                      )}
                    </select>
                  </label>
                </div>
              </div>

              <div className="si-provider-box">
                <div className="si-provider-box-head">
                  <strong>GOOGLE GEMINI CLOUD</strong>
                  <button
                    type="button"
                    className="si-mini-btn active"
                    disabled={testing === "gemini"}
                    onClick={() => runTest("gemini")}
                  >
                    {testing === "gemini" ? "TESTING..." : "TEST GEMINI"}
                  </button>
                </div>
                <div className="si-grid-2">
                  <label>
                    GEMINI API KEY:
                    <input
                      type="password"
                      value={apiKeyInput}
                      onChange={(e) => setApiKeyInput(e.target.value)}
                      placeholder={hasServerKey ? "•••••••••••••••••••• (Configured)" : "Paste Gemini API key"}
                      className="si-modal-input"
                    />
                  </label>
                  <label>
                    CLOUD MODEL:
                    <select value={cloudModel} onChange={(e) => setCloudModel(e.target.value)} className="si-modal-select">
                      <option value="auto">Auto Failover (3.5-flash → 3.6-flash)</option>
                      <option value="gemini-3.5-flash">gemini-3.5-flash</option>
                      <option value="gemini-3.6-flash">gemini-3.6-flash</option>
                      <option value="gemini-3.8-flash">gemini-3.8-flash</option>
                      <option value="gemini-3.5-flash-lite">gemini-3.5-flash-lite</option>
                      <option value="gemini-4-hydrogen">gemini-4-hydrogen</option>
                    </select>
                  </label>
                </div>
              </div>

              <div className="si-provider-box">
                <div className="si-provider-box-head">
                  <strong>CUSTOM OPENAI-COMPATIBLE PROVIDER (Optional)</strong>
                  <button
                    type="button"
                    className="si-mini-btn"
                    disabled={testing === "openai_compat"}
                    onClick={() => runTest("openai_compat")}
                  >
                    {testing === "openai_compat" ? "TESTING..." : "TEST ENDPOINT"}
                  </button>
                </div>
                <div className="si-grid-3">
                  <input
                    type="text"
                    value={openaiCompatUrl}
                    onChange={(e) => setOpenaiCompatUrl(e.target.value)}
                    placeholder="https://api.openai.com/v1"
                    className="si-modal-input"
                  />
                  <input
                    type="text"
                    value={openaiCompatModel}
                    onChange={(e) => setOpenaiCompatModel(e.target.value)}
                    placeholder="Model ID"
                    className="si-modal-input"
                  />
                  <input
                    type="password"
                    value={compatKeyInput}
                    onChange={(e) => setCompatKeyInput(e.target.value)}
                    placeholder="API Key"
                    className="si-modal-input"
                  />
                </div>
              </div>

              {testResult && (
                <div className={`si-test-banner ${testResult.ok ? "ok" : "err"}`}>
                  {testResult.ok
                    ? `✓ ${testResult.provider.toUpperCase()} connected (${testResult.ms}ms)${
                        testResult.model_count ? ` · ${testResult.model_count} models` : ""
                      }${testResult.installed_models ? ` · ${testResult.installed_models.length} local models` : ""}`
                    : `✕ ${testResult.provider.toUpperCase()} failed: ${testResult.error}`}
                </div>
              )}
            </div>
          )}

          {tab === "models" && (
            <div className="si-modal-scroll">
              <div className="si-provider-box-head" style={{ marginBottom: "8px" }}>
                <span>OLLAMA INSTALLED MODELS ({ollamaBaseUrl})</span>
                <button type="button" className="si-mini-btn active" onClick={() => runTest("ollama")}>
                  ↻ DETECT MODELS
                </button>
              </div>
              {installedModels.length === 0 ? (
                <p className="si-empty-hint">
                  No local Ollama models detected. Start Ollama (`ollama serve`) or pull one (`ollama pull qwen3:4b`).
                </p>
              ) : (
                <div className="si-item-list">
                  {installedModels.map((m) => {
                    const isLoaded = loadedModels.includes(m.name);
                    const isSelected = localModel === m.name;
                    return (
                      <div key={m.name} className="si-model-card">
                        <div>
                          <strong>{m.name}</strong>
                          <div className="si-task-meta">
                            {m.size_gb} GB · {m.parameter_size || "4B"} · {m.quantization || "Q4"}
                            {m.family ? ` · ${m.family}` : ""}
                          </div>
                        </div>
                        <div className="si-header-btn-group">
                          {isLoaded && <span className="si-job-badge status-completed">LOADED</span>}
                          <button
                            type="button"
                            className={`si-mini-btn ${isSelected ? "active" : ""}`}
                            onClick={() => setLocalModel(m.name)}
                          >
                            {isSelected ? "SELECTED" : "USE MODEL"}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {tab === "voice" && (
            <div className="si-modal-scroll">
              <div className="si-status-strip">
                <span className={`si-conn-pill ${whisperReady ? "ok" : "warn"}`}>
                  {whisperReady ? "● WHISPER.CPP OFFLINE STT" : "○ WHISPER MISSING"}
                </span>
                <span className={`si-conn-pill ${piperReady?.english ? "ok" : "warn"}`}>
                  {piperReady?.english ? "● PIPER EN" : "○ PIPER EN"}
                </span>
                <span className={`si-conn-pill ${piperReady?.hindi ? "ok" : "warn"}`}>
                  {piperReady?.hindi ? "● PIPER HI" : "○ PIPER HI"}
                </span>
              </div>

              <div className="si-grid-2">
                <label>
                  RECOGNITION LANGUAGE:
                  <select value={recognitionLanguage} onChange={(e) => setRecognitionLanguage(e.target.value)} className="si-modal-select">
                    <option value="auto">Auto Detect (English / Hindi / Hinglish)</option>
                    <option value="hinglish">Hinglish (Mixed Hindi + English)</option>
                    <option value="hindi">Hindi (हिन्दी)</option>
                    <option value="english">English</option>
                  </select>
                </label>

                <label>
                  RESPONSE LANGUAGE:
                  <select value={responseLanguage} onChange={(e) => setResponseLanguage(e.target.value)} className="si-modal-select">
                    <option value="match_user">Match User (Auto Adapt)</option>
                    <option value="hinglish">Hinglish (Natural Roman Hindi+English)</option>
                    <option value="hindi">Hindi (हिन्दी)</option>
                    <option value="english">English</option>
                  </select>
                </label>
              </div>

              <div className="si-grid-2">
                <label>
                  SPEECH RECOGNITION ENGINE:
                  <select value={sttEngine} onChange={(e) => setSttEngine(e.target.value)} className="si-modal-select">
                    <option value="whisper">Whisper.cpp (100% Offline Multilingual)</option>
                    <option value="auto">Auto (Whisper Offline + Browser Online)</option>
                    <option value="browser">Browser Speech API</option>
                  </select>
                </label>

                <label>
                  VOICE ACTIVATION MODE:
                  <select value={voiceMode} onChange={(e) => setVoiceMode(e.target.value)} className="si-modal-select">
                    <option value="manual">Manual (Click Mic / Orb)</option>
                    <option value="handsfree">Hands-Free (Continuous Conversation)</option>
                    <option value="wakeword">Wake Word (&ldquo;Hey SI&rdquo; / &ldquo;Jarvis&rdquo;)</option>
                  </select>
                </label>
              </div>

              <div className="si-grid-2">
                <label>
                  VOICE LANGUAGE:
                  <select value={voiceLanguage} onChange={(e) => setVoiceLanguage(e.target.value)} className="si-modal-select">
                    <option value="auto">Auto Select (Matches Reply)</option>
                    <option value="hinglish">Hinglish (Indian English Neural)</option>
                    <option value="hindi">Hindi (Swara / Piper Hindi)</option>
                    <option value="english">English (Ava / Piper EN)</option>
                  </select>
                </label>

                <label>
                  VOICE SELECTION:
                  <select value={voiceId} onChange={(e) => setVoiceId(e.target.value)} className="si-modal-select">
                    {voicePresets.map((vp) => (
                      <option key={vp.id} value={vp.id}>
                        {vp.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <label>
                SPEAKING SPEED ({voiceSpeed.toFixed(2)}x):
                <div className="si-inline-row" style={{ alignItems: "center" }}>
                  <input
                    type="range"
                    min="0.80"
                    max="1.15"
                    step="0.02"
                    value={voiceSpeed}
                    onChange={(e) => setVoiceSpeed(parseFloat(e.target.value))}
                    style={{ flex: 1, accentColor: "var(--si-red)" }}
                  />
                  <button
                    type="button"
                    className="si-mini-btn active"
                    onClick={() =>
                      onTestVoice(
                        voiceLanguage === "hindi"
                          ? "नमस्ते ऑपरेटर, सभी सिस्टम पूरी तरह से काम कर रहे हैं।"
                          : voiceLanguage === "hinglish"
                          ? "Namaste Operator, sabhi systems online hain aur main madad ke liye ready hoon."
                          : "Hello Operator. Local and cloud systems are ready whenever you need me.",
                        voiceId,
                        voiceSpeed,
                        voiceLanguage
                      )
                    }
                  >
                    ▶ TEST VOICE
                  </button>
                </div>
              </label>
            </div>
          )}

          <div className="si-modal-footer" style={{ marginTop: "16px" }}>
            <button type="button" className="si-hud-btn" onClick={onClose}>
              Close
            </button>
            <button type="submit" className="si-hud-btn active" disabled={saving}>
              {saving ? "Saving..." : "Save Configuration"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
