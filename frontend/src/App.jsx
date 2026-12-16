import { useState, useEffect, useRef, useCallback } from "react";
import AgentMeshCanvas from "./components/AgentMeshCanvas";
import MarkdownView from "./components/MarkdownView";
import CommandCenterDrawer from "./components/CommandCenterDrawer";
import ProviderSettingsModal from "./components/ProviderSettingsModal";
import { startWavCapture } from "./utils/audioRecorder";
import "./App.css";

const API_BASE =
  window.location.port === "8000" || import.meta.env.DEV
    ? ""
    : "http://localhost:8000";

const QUICK_PROMPTS = [
  "Morning Briefing",
  "System performance check karo",
  "Meri latest PDF find kar",
  "Capture my screen",
];

const QUICK_LAPTOP_MACROS = [
  { label: "Focus", payload: { mode: "focus" } },
  { label: "Night", payload: { mode: "night" } },
  { label: "Mute", payload: { action: "mute" } },
  { label: "Bright 70%", payload: { action: "set_brightness", value: "70" } },
  { label: "Clean PC", payload: { mode: "clean" } },
  { label: "Lock", payload: { action: "lock_screen" } },
];

function formatTime(isoOrDate) {
  const d = isoOrDate ? new Date(isoOrDate) : new Date();
  if (Number.isNaN(d.getTime())) {
    return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function cleanForSpeech(markdownText) {
  return markdownText
    .replace(/```[\s\S]*?```/g, " Code ready on screen. ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/[*_#>~]/g, "")
    .replace(/https?:\/\/\S+/g, "link")
    .replace(/\n+/g, ". ")
    .replace(/\s+/g, " ")
    .trim();
}

export default function App() {
  const [orbState, setOrbState] = useState("idle");
  const [audioLevel, setAudioLevel] = useState(0);
  const [inputText, setInputText] = useState("");
  const [theme, setTheme] = useState(() => localStorage.getItem("si_theme") || "dark");
  const [chatExpanded, setChatExpanded] = useState(true);

  const [conversation, setConversation] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [notes, setNotes] = useState([]);
  const [routines, setRoutines] = useState([]);
  const [memories, setMemories] = useState([]);
  const [brainData, setBrainData] = useState({
    stats: { skills_count: 0, lessons_count: 0, episodes_trained: 0, success_rate: 100, avg_confidence: 0, time_bucket: "" },
    skills: [],
    lessons: [],
  });
  const [jobs, setJobs] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [files, setFiles] = useState({ outputs: [], screenshots: [] });
  const [insights, setInsights] = useState([]);
  const [activity, setActivity] = useState([]);
  const [telemetry, setTelemetry] = useState(null);
  const [intelTelemetry, setIntelTelemetry] = useState(null);
  const [plans, setPlans] = useState([]);
  const [connectivity, setConnectivity] = useState(null);
  const [cacheStats, setCacheStats] = useState(null);

  const [operationMode, setOperationMode] = useState("automatic");
  const [privacyPolicy, setPrivacyPolicy] = useState("strict");
  const [preferredProvider, setPreferredProvider] = useState("auto");
  const [localModel, setLocalModel] = useState("auto");
  const [cloudModel, setCloudModel] = useState("auto");
  const [ollamaBaseUrl, setOllamaBaseUrl] = useState("http://127.0.0.1:11434/v1");
  const [openaiCompatUrl, setOpenaiCompatUrl] = useState("");
  const [openaiCompatModel, setOpenaiCompatModel] = useState("");
  const [activeProvider, setActiveProvider] = useState("ollama");

  const [liveStatus, setLiveStatus] = useState("");
  const [liveRouteInfo, setLiveRouteInfo] = useState(null);
  const [liveTools, setLiveTools] = useState([]);
  const [streamingText, setStreamingText] = useState("");
  const [toastMsg, setToastMsg] = useState("");

  const [isVoiceActive, setIsVoiceActive] = useState(false);
  const [voiceSupported, setVoiceSupported] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [voiceMode, setVoiceMode] = useState("manual");
  const [voiceId, setVoiceId] = useState("ava");
  const [voiceSpeed, setVoiceSpeed] = useState(0.94);
  const [recognitionLanguage, setRecognitionLanguage] = useState("auto");
  const [responseLanguage, setResponseLanguage] = useState("match_user");
  const [voiceLanguage, setVoiceLanguage] = useState("auto");
  const [sttEngine, setSttEngine] = useState("whisper");
  const [whisperReady, setWhisperReady] = useState(false);
  const [piperReady, setPiperReady] = useState({ english: false, hindi: false });
  const [voicePresets, setVoicePresets] = useState([
    { id: "ava", label: "Ava Velvet — Warm & Soft Multilingual (Default)" },
    { id: "velvet", label: "Emma Soft — Late-Night Soothing Whisper" },
    { id: "aria", label: "Aria Natural — Gentle Human Studio" },
    { id: "jarvis", label: "JARVIS Calm — Smooth British Operator" },
    { id: "andrew", label: "Brian / Madhur — Calm Human Male" },
  ]);

  const [pcControlArmed, setPcControlArmed] = useState(true);
  const [fullApproval, setFullApproval] = useState(false);
  const [decidingApprovalId, setDecidingApprovalId] = useState("");
  const [toolCount, setToolCount] = useState(44);
  const [activeModel, setActiveModel] = useState("si-operator:latest");
  const [preferredModel, setPreferredModel] = useState("auto");
  const [availableModels, setAvailableModels] = useState([
    "auto",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
    "local",
  ]);
  const [hasServerKey, setHasServerKey] = useState(false);
  const [backendOnline, setBackendOnline] = useState(false);

  const [showSettings, setShowSettings] = useState(false);
  const [showCommandCenter, setShowCommandCenter] = useState(false);
  const [expandedToolsMsgIdx, setExpandedToolsMsgIdx] = useState(null);

  const recognitionRef = useRef(null);
  const audioIntervalRef = useRef(null);
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);
  const voiceTranscriptRef = useRef("");
  const submitOnVoiceEndRef = useRef(false);
  const voiceModeRef = useRef(voiceMode);
  const ttsEnabledRef = useRef(ttsEnabled);
  const voiceIdRef = useRef(voiceId);
  const voiceSpeedRef = useRef(voiceSpeed);
  const voiceLanguageRef = useRef(voiceLanguage);
  const recognitionLanguageRef = useRef(recognitionLanguage);
  const sttEngineRef = useRef(sttEngine);
  const whisperReadyRef = useRef(whisperReady);
  const connectivityRef = useRef(connectivity);
  const wavRecorderRef = useRef(null);
  const handleSubmitRef = useRef(null);
  const abortControllerRef = useRef(null);
  const ttsAbortRef = useRef(null);
  const audioPlayerRef = useRef(null);
  const audioAnimRef = useRef(0);
  const audioCtxRef = useRef(null);

  useEffect(() => { voiceModeRef.current = voiceMode; }, [voiceMode]);
  useEffect(() => { ttsEnabledRef.current = ttsEnabled; }, [ttsEnabled]);
  useEffect(() => { voiceIdRef.current = voiceId; }, [voiceId]);
  useEffect(() => { voiceSpeedRef.current = voiceSpeed; }, [voiceSpeed]);
  useEffect(() => { connectivityRef.current = connectivity; }, [connectivity]);
  useEffect(() => { voiceLanguageRef.current = voiceLanguage; }, [voiceLanguage]);
  useEffect(() => { recognitionLanguageRef.current = recognitionLanguage; }, [recognitionLanguage]);
  useEffect(() => { sttEngineRef.current = sttEngine; }, [sttEngine]);
  useEffect(() => { whisperReadyRef.current = whisperReady; }, [whisperReady]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("si_theme", theme);
  }, [theme]);

  const showToast = useCallback((msg) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg((cur) => (cur === msg ? "" : cur)), 2600);
  }, []);

  const syncDashboardData = useCallback(async () => {
    try {
      const [histRes, taskRes, noteRes, routRes, memRes, brainRes, jobRes, planRes, telRes, appRes, fileRes, actRes, insRes] =
        await Promise.all([
          fetch(`${API_BASE}/api/history`),
          fetch(`${API_BASE}/api/tasks`),
          fetch(`${API_BASE}/api/notes`),
          fetch(`${API_BASE}/api/routines`),
          fetch(`${API_BASE}/api/memories`),
          fetch(`${API_BASE}/api/brain/status`),
          fetch(`${API_BASE}/api/jobs`),
          fetch(`${API_BASE}/api/plans?limit=15`),
          fetch(`${API_BASE}/api/intelligence/telemetry?limit=40`),
          fetch(`${API_BASE}/api/approvals`),
          fetch(`${API_BASE}/api/files`),
          fetch(`${API_BASE}/api/activity`),
          fetch(`${API_BASE}/api/insights`),
        ]);

      if (histRes.ok) {
        const h = await histRes.json();
        if (Array.isArray(h.messages)) {
          setConversation(
            h.messages.map((m) => ({
              sender: m.sender,
              text: m.text,
              model: m.model,
              actions: m.actions || [],
              time: formatTime(m.created_at),
            }))
          );
        }
      }
      if (taskRes.ok) setTasks((await taskRes.json()).tasks || []);
      if (noteRes.ok) setNotes((await noteRes.json()).notes || []);
      if (routRes.ok) setRoutines((await routRes.json()).routines || []);
      if (memRes.ok) setMemories((await memRes.json()).memories || []);
      if (brainRes.ok) setBrainData(await brainRes.json());
      if (jobRes.ok) setJobs((await jobRes.json()).jobs || []);
      if (planRes.ok) setPlans((await planRes.json()).plans || []);
      if (telRes.ok) setIntelTelemetry(await telRes.json());
      if (appRes.ok) setApprovals((await appRes.json()).approvals || []);
      if (fileRes.ok) setFiles(await fileRes.json());
      if (actRes.ok) setActivity((await actRes.json()).activity || []);
      if (insRes.ok) setInsights((await insRes.json()).insights || []);
    } catch {
      /* offline */
    }
  }, []);

  const checkBackend = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/status`, {
        signal: AbortSignal.timeout(3000),
      });
      if (res.ok) {
        const data = await res.json();
        setBackendOnline(true);
        setHasServerKey(Boolean(data.has_api_key));
        if (data.model) setActiveModel(data.model);
        if (data.preferred_model) setPreferredModel(data.preferred_model);
        if (Array.isArray(data.available_models) && data.available_models.length > 0) {
          setAvailableModels(data.available_models);
        }
        if (data.active_provider) setActiveProvider(data.active_provider);
        if (data.operation_mode) setOperationMode(data.operation_mode);
        if (data.privacy_policy) setPrivacyPolicy(data.privacy_policy);
        if (data.preferred_provider) setPreferredProvider(data.preferred_provider);
        if (data.local_model) setLocalModel(data.local_model);
        if (data.cloud_model) setCloudModel(data.cloud_model);
        if (data.ollama_base_url) setOllamaBaseUrl(data.ollama_base_url);
        if (typeof data.openai_compat_url === "string") setOpenaiCompatUrl(data.openai_compat_url);
        if (typeof data.openai_compat_model === "string") setOpenaiCompatModel(data.openai_compat_model);
        if (typeof data.pc_control_armed === "boolean") setPcControlArmed(data.pc_control_armed);
        if (typeof data.full_approval === "boolean") setFullApproval(data.full_approval);
        if (data.voice_id) setVoiceId(data.voice_id);
        if (typeof data.voice_speed === "number") setVoiceSpeed(data.voice_speed);
        if (Array.isArray(data.voice_presets)) setVoicePresets(data.voice_presets);
        if (data.recognition_language) setRecognitionLanguage(data.recognition_language);
        if (data.response_language) setResponseLanguage(data.response_language);
        if (data.voice_language) setVoiceLanguage(data.voice_language);
        if (data.stt_engine) setSttEngine(data.stt_engine);
        if (typeof data.whisper_ready === "boolean") {
          setWhisperReady(data.whisper_ready);
          if (data.whisper_ready) setVoiceSupported(true);
        }
        if (data.piper_ready) setPiperReady(data.piper_ready);
        if (data.tool_count) setToolCount(data.tool_count);
        if (data.telemetry) setTelemetry(data.telemetry);
        if (data.connectivity) setConnectivity(data.connectivity);
        if (data.cache) setCacheStats(data.cache);
        if (typeof data.pending_approvals_count === "number" && data.pending_approvals_count > 0) {
          const appRes = await fetch(`${API_BASE}/api/approvals`);
          if (appRes.ok) setApprovals((await appRes.json()).approvals || []);
        }
        return true;
      }
    } catch {
      /* offline */
    }
    setBackendOnline(false);
    return false;
  }, []);

  useEffect(() => {
    (async () => {
      const online = await checkBackend();
      if (online) await syncDashboardData();
    })();
    const interval = setInterval(checkBackend, 6000);
    return () => clearInterval(interval);
  }, [checkBackend, syncDashboardData]);

  const stopSpeech = useCallback(() => {
    if (ttsAbortRef.current) {
      ttsAbortRef.current.abort();
      ttsAbortRef.current = null;
    }
    if (audioPlayerRef.current) {
      try {
        audioPlayerRef.current.pause();
        audioPlayerRef.current.src = "";
      } catch {
        /* ignore */
      }
      audioPlayerRef.current = null;
    }
    if (audioAnimRef.current) {
      cancelAnimationFrame(audioAnimRef.current);
      audioAnimRef.current = 0;
    }
    window.speechSynthesis?.cancel();
    if (audioIntervalRef.current) clearInterval(audioIntervalRef.current);
    setAudioLevel(0);
    setOrbState((prev) => (prev === "speaking" ? "idle" : prev));
  }, []);

  const submitAudioToWhisper = useCallback(async (wavBlob) => {
    if (!wavBlob || wavBlob.size < 2000) {
      setOrbState("idle");
      return;
    }
    setOrbState("thinking");
    setLiveStatus("Listening via Whisper.cpp...");
    try {
      const langParam = encodeURIComponent(recognitionLanguageRef.current || "auto");
      const res = await fetch(`${API_BASE}/api/stt?lang=${langParam}`, {
        method: "POST",
        headers: { "Content-Type": "audio/wav" },
        body: wavBlob,
      });
      if (!res.ok) throw new Error(`STT HTTP ${res.status}`);
      const data = await res.json();
      const spoken = (data.text || "").trim();
      setLiveStatus("");
      if (!spoken) {
        setOrbState("idle");
        return;
      }
      if (voiceModeRef.current === "wakeword") {
        const wakeMatch = spoken.match(/\b(?:hey\s+si|hey\s+s\.?i\.?|jarvis|namaste\s+si)\b[,:]?\s*(.*)/i);
        if (!wakeMatch) {
          setOrbState("idle");
          return;
        }
        const cmd = (wakeMatch[1] || "").trim();
        if (!cmd) {
          setOrbState("idle");
          return;
        }
        setInputText(cmd);
        if (handleSubmitRef.current) handleSubmitRef.current(cmd);
        return;
      }
      setInputText(spoken);
      if (handleSubmitRef.current) handleSubmitRef.current(spoken);
    } catch {
      setLiveStatus("");
      setOrbState("idle");
    }
  }, []);

  const startVoiceCapture = useCallback(async () => {
    const useWhisper =
      whisperReadyRef.current &&
      (sttEngineRef.current === "whisper" ||
        (sttEngineRef.current === "auto" && connectivityRef.current?.internet_online === false) ||
        !recognitionRef.current);

    if (useWhisper && navigator.mediaDevices?.getUserMedia) {
      try {
        setIsVoiceActive(true);
        setOrbState("listening");
        wavRecorderRef.current = await startWavCapture({
          onLevel: (lvl) => setAudioLevel(lvl),
          onAutoStop: (blob) => {
            wavRecorderRef.current = null;
            setIsVoiceActive(false);
            setAudioLevel(0);
            submitAudioToWhisper(blob);
          },
        });
        return;
      } catch {
        setIsVoiceActive(false);
        setOrbState("idle");
      }
    }

    if (!recognitionRef.current) return;
    voiceTranscriptRef.current = "";
    submitOnVoiceEndRef.current = true;
    const recLang = recognitionLanguageRef.current;
    recognitionRef.current.lang = recLang === "hindi" ? "hi-IN" : recLang === "hinglish" ? "en-IN" : "en-US";
    try {
      recognitionRef.current.start();
    } catch {
      /* already started */
    }
  }, [submitAudioToWhisper]);

  const speakBrowserFallback = useCallback(
    (text) => {
      if (!window.speechSynthesis) {
        setOrbState("idle");
        if (voiceModeRef.current !== "manual") setTimeout(startVoiceCapture, 350);
        return;
      }
      window.speechSynthesis.cancel();
      const cleanText = cleanForSpeech(text);
      if (!cleanText) {
        setOrbState("idle");
        return;
      }

      const utterance = new SpeechSynthesisUtterance(cleanText.slice(0, 1100));
      utterance.rate = Math.max(0.8, Math.min(1.15, voiceSpeedRef.current));
      utterance.pitch = 0.98;
      utterance.volume = 0.88;

      const voices = window.speechSynthesis.getVoices();
      const selectedVoice =
        voices.find((v) => /ava|emma|jenny|aria|sonia/i.test(v.name) && v.lang.startsWith("en")) ||
        voices.find((v) => /natural|online|google/i.test(v.name) && v.lang.startsWith("en")) ||
        voices.find((v) => v.lang.startsWith("en"));
      if (selectedVoice) utterance.voice = selectedVoice;

      setOrbState("speaking");
      if (audioIntervalRef.current) clearInterval(audioIntervalRef.current);
      audioIntervalRef.current = setInterval(() => {
        setAudioLevel(Math.max(0, Math.min(1, 0.3 + Math.random() * 0.45)));
      }, 80);

      const finish = () => {
        if (audioIntervalRef.current) clearInterval(audioIntervalRef.current);
        setAudioLevel(0);
        setOrbState("idle");
        if (voiceModeRef.current !== "manual") setTimeout(startVoiceCapture, 400);
      };

      utterance.onend = finish;
      utterance.onerror = finish;
      window.speechSynthesis.speak(utterance);
    },
    [startVoiceCapture]
  );

  const speakResponse = useCallback(
    async (text, overrideVoiceId, overrideSpeed, overrideVoiceLang) => {
      if (!ttsEnabledRef.current) {
        setOrbState("idle");
        if (voiceModeRef.current !== "manual") setTimeout(startVoiceCapture, 350);
        return;
      }

      stopSpeech();
      const cleanText = cleanForSpeech(text);
      if (!cleanText) {
        setOrbState("idle");
        return;
      }

      const controller = new AbortController();
      ttsAbortRef.current = controller;

      try {
        const res = await fetch(`${API_BASE}/api/tts`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: cleanText,
            voice_id: overrideVoiceId || voiceIdRef.current,
            voice_speed: overrideSpeed || voiceSpeedRef.current,
            voice_language: overrideVoiceLang || voiceLanguageRef.current,
          }),
          signal: controller.signal,
        });

        if (!res.ok) throw new Error(`TTS HTTP ${res.status}`);
        const blob = await res.blob();
        if (controller.signal.aborted || blob.size === 0) return;

        const objectUrl = URL.createObjectURL(blob);
        const audio = new Audio(objectUrl);
        audio.volume = 0.88;
        audioPlayerRef.current = audio;

        let analyser = null;
        let dataArray = null;
        try {
          const AudioCtx = window.AudioContext || window.webkitAudioContext;
          if (AudioCtx) {
            if (!audioCtxRef.current) audioCtxRef.current = new AudioCtx();
            if (audioCtxRef.current.state === "suspended") await audioCtxRef.current.resume();
            const src = audioCtxRef.current.createMediaElementSource(audio);
            analyser = audioCtxRef.current.createAnalyser();
            analyser.fftSize = 64;
            src.connect(analyser);
            analyser.connect(audioCtxRef.current.destination);
            dataArray = new Uint8Array(analyser.frequencyBinCount);
          }
        } catch {
          analyser = null;
        }

        const updateMeter = () => {
          if (!audioPlayerRef.current || audioPlayerRef.current.paused) return;
          if (analyser && dataArray) {
            analyser.getByteFrequencyData(dataArray);
            const avg = dataArray.reduce((s, v) => s + v, 0) / dataArray.length;
            setAudioLevel(Math.max(0.08, Math.min(1, avg / 115)));
          } else {
            setAudioLevel(Math.max(0, Math.min(1, 0.28 + Math.sin(Date.now() * 0.01) * 0.22)));
          }
          audioAnimRef.current = requestAnimationFrame(updateMeter);
        };

        const cleanup = () => {
          if (audioAnimRef.current) cancelAnimationFrame(audioAnimRef.current);
          audioAnimRef.current = 0;
          URL.revokeObjectURL(objectUrl);
          if (audioPlayerRef.current === audio) audioPlayerRef.current = null;
          setAudioLevel(0);
          setOrbState("idle");
          if (voiceModeRef.current !== "manual") setTimeout(startVoiceCapture, 400);
        };

        audio.onplay = () => {
          setOrbState("speaking");
          updateMeter();
        };
        audio.onended = cleanup;
        audio.onerror = () => {
          cleanup();
          speakBrowserFallback(text);
        };

        await audio.play();
      } catch (err) {
        if (err.name === "AbortError") return;
        speakBrowserFallback(text);
      }
    },
    [speakBrowserFallback, startVoiceCapture, stopSpeech]
  );

  // Browser SpeechRecognition fallback
  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) return;
    setVoiceSupported(true);
    const recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.lang = "en-US";

    recognition.onstart = () => {
      setIsVoiceActive(true);
      setOrbState("listening");
    };

    recognition.onresult = (event) => {
      const transcript = Array.from(event.results).map((r) => r[0].transcript).join("");
      voiceTranscriptRef.current = transcript;
      if (voiceModeRef.current !== "wakeword") setInputText(transcript);
    };

    recognition.onerror = () => {
      submitOnVoiceEndRef.current = false;
      setIsVoiceActive(false);
      setOrbState("idle");
    };

    recognition.onend = () => {
      setIsVoiceActive(false);
      const spoken = voiceTranscriptRef.current.trim();
      const shouldSubmit = submitOnVoiceEndRef.current;
      submitOnVoiceEndRef.current = false;

      if (voiceModeRef.current === "wakeword") {
        const wakeMatch = spoken.match(/\b(?:hey\s+si|hey\s+s\.?i\.?|jarvis)\b[,:]?\s*(.*)/i);
        if (wakeMatch) {
          const cmd = (wakeMatch[1] || "").trim();
          if (cmd && handleSubmitRef.current) {
            setInputText(cmd);
            handleSubmitRef.current(cmd);
            return;
          }
          speakResponse("Yes, Operator?");
          return;
        }
        setOrbState("idle");
        setTimeout(startVoiceCapture, 300);
        return;
      }

      if (shouldSubmit && spoken && handleSubmitRef.current) {
        handleSubmitRef.current(spoken);
      } else {
        setOrbState((prev) => (prev === "listening" ? "idle" : prev));
      }
    };

    recognitionRef.current = recognition;
  }, [speakResponse, startVoiceCapture]);

  // Keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
      } else if (
        e.key === "/" &&
        document.activeElement?.tagName !== "INPUT" &&
        document.activeElement?.tagName !== "TEXTAREA"
      ) {
        e.preventDefault();
        inputRef.current?.focus();
      } else if (e.key === "Escape") {
        stopSpeech();
        setShowSettings(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [stopSpeech]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [conversation, streamingText, orbState]);

  const applySnapshot = (data) => {
    if (Array.isArray(data.tasks)) setTasks(data.tasks);
    if (Array.isArray(data.notes)) setNotes(data.notes);
    if (Array.isArray(data.memories)) setMemories(data.memories);
    if (Array.isArray(data.jobs)) setJobs(data.jobs);
    if (Array.isArray(data.approvals)) setApprovals(data.approvals);
    if (Array.isArray(data.activity)) setActivity(data.activity);
  };

  const handleSubmit = async (promptToSend) => {
    const query = (promptToSend ?? inputText).trim();
    if (!query || orbState === "thinking") return;

    stopSpeech();
    if (recognitionRef.current && isVoiceActive) {
      submitOnVoiceEndRef.current = false;
      recognitionRef.current.stop();
    }

    setChatExpanded(true);
    setConversation((prev) => [...prev, { sender: "user", text: query, time: formatTime() }]);
    setInputText("");
    setOrbState("thinking");
    setLiveStatus("Dispatching...");
    setLiveRouteInfo(null);
    setLiveTools([]);
    setStreamingText("");

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const res = await fetch(`${API_BASE}/api/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: query, preferred_model: preferredModel }),
        signal: controller.signal,
      });

      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n\n");
        buffer = lines.pop() || "";

        for (const block of lines) {
          const dataLine = block.split("\n").find((l) => l.startsWith("data: "));
          if (!dataLine) continue;
          let ev;
          try {
            ev = JSON.parse(dataLine.slice(6));
          } catch {
            continue;
          }

          if (ev.type === "status") {
            setLiveStatus(ev.message || "Processing...");
            if (ev.route_tier || ev.privacy_level || ev.routing_explanation || ev.plan_id) {
              setLiveRouteInfo({
                tier: ev.route_tier || "",
                privacyLevel: ev.privacy_level || "",
                explanation: ev.routing_explanation || "",
                planId: ev.plan_id || "",
              });
            }
          } else if (ev.type === "chunk") {
            setStreamingText((prev) => prev + (ev.delta || ""));
          } else if (ev.type === "tool_start") {
            setStreamingText("");
            setLiveTools((prev) => [...prev, { tool: ev.tool, args: ev.args || {}, status: "running" }]);
            setLiveStatus(`Running ${ev.tool}...`);
          } else if (ev.type === "tool_result") {
            const act = ev.action;
            setLiveTools((prev) => {
              const copy = [...prev];
              const idx = copy.findIndex((x) => x.tool === act.tool && x.status === "running");
              if (idx >= 0) copy[idx] = { ...copy[idx], ...act, status: act.ok ? "ok" : "err" };
              else copy.push({ ...act, status: act.ok ? "ok" : "err" });
              return copy;
            });
          } else if (ev.type === "approval_required" && ev.approval) {
            setApprovals((prev) => [ev.approval, ...prev.filter((a) => a.id !== ev.approval.id)]);
          } else if (ev.type === "done") {
            setBackendOnline(true);
            applySnapshot(ev);
            if (ev.model) setActiveModel(ev.model);
            if (ev.provider) setActiveProvider(ev.provider);
            setLiveStatus("");
            setLiveRouteInfo(null);
            setLiveTools([]);
            setStreamingText("");
            if (ev.plan) {
              setPlans((prev) => [ev.plan, ...prev.filter((p) => (p.plan_id || p.id) !== (ev.plan.plan_id || ev.plan.id))].slice(0, 15));
            }
            fetch(`${API_BASE}/api/intelligence/telemetry?limit=40`).then((r) => (r.ok ? r.json() : null)).then((t) => t && setIntelTelemetry(t));
            setConversation((prev) => [
              ...prev,
              {
                sender: "si",
                text: ev.response,
                model: ev.model || activeModel,
                provider: ev.provider || activeProvider,
                route_tier: ev.route_tier,
                privacy_level: ev.privacy_level,
                routing_explanation: ev.routing_explanation,
                telemetry: ev.telemetry || null,
                response_language: ev.response_language,
                duration_ms: ev.duration_ms,
                actions: ev.actions || [],
                time: formatTime(),
              },
            ]);
            fetch(`${API_BASE}/api/files`).then((r) => (r.ok ? r.json() : null)).then((f) => f && setFiles(f));
            if (Array.isArray(ev.actions) && ev.actions.some((a) => a.tool === "switch_model")) {
              checkBackend();
            }
            speakResponse(ev.response);
          } else if (ev.type === "error") {
            applySnapshot(ev);
            setLiveStatus("");
            setLiveTools([]);
            setStreamingText("");
            setConversation((prev) => [
              ...prev,
              { sender: "system-error", text: ev.error || "Execution error.", time: formatTime() },
            ]);
            setOrbState("idle");
          }
        }
      }
    } catch (err) {
      if (err.name === "AbortError") {
        setLiveStatus("");
        setLiveTools([]);
        setStreamingText("");
        setOrbState("idle");
        return;
      }
      setBackendOnline(false);
      setLiveStatus("");
      setLiveTools([]);
      setStreamingText("");
      setConversation((prev) => [
        ...prev,
        {
          sender: "system-error",
          text: "SI backend offline. Start `server.py` on port 8000.",
          time: formatTime(),
        },
      ]);
      setOrbState("idle");
    }
  };

  useEffect(() => { handleSubmitRef.current = handleSubmit; });

  const handleRunInBackground = async () => {
    const query = inputText.trim();
    if (!query) return;
    setInputText("");
    try {
      const res = await fetch(`${API_BASE}/api/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: query, preferred_model: preferredModel }),
      });
      if (res.ok) {
        const data = await res.json();
        setJobs(data.jobs || []);
        showToast(`Queued job ${data.job.id}`);
      }
    } catch {
      showToast("Failed to queue job");
    }
  };

  const handleLaptopCommand = async (payload) => {
    try {
      const res = await fetch(`${API_BASE}/api/laptop/command`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (data.pending_approval && data.approval) {
        setApprovals((prev) => [data.approval, ...prev]);
        return;
      }
      if (data.ok) {
        const label = data.mode
          ? `${data.mode} mode active`
          : data.volume_percent !== undefined
          ? `Volume ${data.volume_percent}%`
          : data.brightness_percent !== undefined
          ? `Brightness ${data.brightness_percent}%`
          : data.muted !== undefined
          ? (data.muted ? "Audio muted" : "Audio unmuted")
          : `Executed ${payload.action || payload.mode}`;
        showToast(label);
      } else {
        showToast(data.error || "Command blocked");
      }
    } catch {
      showToast("Laptop control unavailable");
    }
  };

  const handleSetTrustMode = async (trustMode) => {
    try {
      const res = await fetch(`${API_BASE}/api/control/arm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ trust_mode: trustMode }),
      });
      if (res.ok) {
        const data = await res.json();
        setPcControlArmed(Boolean(data.pc_control_armed));
        setFullApproval(Boolean(data.full_approval));
        showToast(
          trustMode === "full"
            ? "Full Approval Active — Seamless Execution"
            : trustMode === "guarded"
            ? "Guarded Mode — Confirm Risky Ops"
            : "Safe Read-Only Mode"
        );
      }
    } catch {
      /* ignore */
    }
  };

  const handleEmergencyStop = async () => {
    stopSpeech();
    if (wavRecorderRef.current) {
      wavRecorderRef.current.stop();
      wavRecorderRef.current = null;
    }
    if (abortControllerRef.current) abortControllerRef.current.abort();
    setOrbState("idle");
    setLiveStatus("");
    setLiveTools([]);
    setStreamingText("");
    try {
      await fetch(`${API_BASE}/api/stop`, { method: "POST" });
      await syncDashboardData();
      showToast("Emergency STOP triggered");
    } catch {
      /* ignore */
    }
  };

  const handleDecision = async (approvalId, approve, enableFull = false) => {
    setDecidingApprovalId(approvalId);
    try {
      const res = await fetch(`${API_BASE}/api/approvals/${approvalId}/decide`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approve, enable_full_approval: enableFull }),
      });
      if (res.ok) {
        const data = await res.json();
        applySnapshot(data);
        if (typeof data.full_approval === "boolean") setFullApproval(data.full_approval);
        if (typeof data.pc_control_armed === "boolean") setPcControlArmed(data.pc_control_armed);
        const msg = approve
          ? `Approved & executed \`${data.approval?.tool_name}\`: ${
              data.result?.ok ? "Completed." : data.result?.error || "Finished."
            }${enableFull ? " (Full Approval enabled)" : ""}`
          : `Denied \`${data.approval?.tool_name}\`.`;
        setConversation((prev) => [
          ...prev,
          { sender: "si", text: msg, model: "safety", actions: [], time: formatTime() },
        ]);
        showToast(approve ? (enableFull ? "Approved + Full Auto Active" : "Executed") : "Action Denied");
      }
    } catch {
      showToast("Approval update failed");
    } finally {
      setDecidingApprovalId("");
    }
  };

  const handleApproveAll = async () => {
    setDecidingApprovalId("__all__");
    try {
      await fetch(`${API_BASE}/api/control/arm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ trust_mode: "full" }),
      });
      const res = await fetch(`${API_BASE}/api/approvals/approve-all`, { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        applySnapshot(data);
        setPcControlArmed(true);
        setFullApproval(true);
        showToast(`Approved all (${data.count || 0}) & enabled Full Auto`);
      }
    } catch {
      showToast("Approve all failed");
    } finally {
      setDecidingApprovalId("");
    }
  };

  const formatToolTarget = (args) => {
    if (!args || typeof args !== "object") return "";
    for (const key of ["command", "package_id_or_name", "app_name", "process_name", "path", "folder_path", "url", "action", "query", "model_name"]) {
      if (args[key]) return String(args[key]);
    }
    const entries = Object.entries(args).filter(([, v]) => v !== "" && v !== undefined && v !== null);
    if (entries.length === 0) return "";
    return entries.map(([k, v]) => `${k}=${String(v)}`).join(" · ");
  };

  const handleMicClick = () => {
    if (orbState === "speaking") {
      stopSpeech();
      return;
    }
    if (wavRecorderRef.current) {
      const blob = wavRecorderRef.current.stop();
      wavRecorderRef.current = null;
      setIsVoiceActive(false);
      setAudioLevel(0);
      if (blob) submitAudioToWhisper(blob);
      return;
    }
    if (whisperReadyRef.current || recognitionRef.current) {
      if (isVoiceActive && recognitionRef.current) {
        submitOnVoiceEndRef.current = true;
        recognitionRef.current.stop();
      } else {
        startVoiceCapture();
      }
    }
  };

  const switchModel = async (nextModel) => {
    const prev = preferredModel;
    setPreferredModel(nextModel);
    try {
      const res = await fetch(`${API_BASE}/api/model/switch`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model: nextModel }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.preferred_model) setPreferredModel(data.preferred_model);
        if (data.model) setActiveModel(data.model);
        if (data.active_provider) setActiveProvider(data.active_provider);
        if (data.operation_mode) setOperationMode(data.operation_mode);
        if (data.privacy_policy) setPrivacyPolicy(data.privacy_policy);
        if (data.preferred_provider) setPreferredProvider(data.preferred_provider);
        if (data.local_model) setLocalModel(data.local_model);
        if (data.cloud_model) setCloudModel(data.cloud_model);
        if (Array.isArray(data.available_models) && data.available_models.length > 0) {
          setAvailableModels(data.available_models);
        }
        showToast(`Model: ${(data.model || nextModel).replace(":latest", "")}`);
        return;
      }
      setPreferredModel(prev);
    } catch {
      setPreferredModel(prev);
      showToast("Failed to switch model");
    }
  };

  const formatModelLabel = (m) => {
    if (m === "auto") return "Auto · Gemini/Ollama";
    if (m === "local") return "Local · Auto Ollama";
    if (m.startsWith("ollama:")) return `Local · ${m.slice(7).replace(":latest", "")}`;
    return `Cloud · ${m}`;
  };

  const cycleOperationMode = async () => {
    const order = ["automatic", "local", "cloud"];
    const next = order[(order.indexOf(operationMode) + 1) % order.length];
    setOperationMode(next);
    try {
      await fetch(`${API_BASE}/api/config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ operation_mode: next }),
      });
      await checkBackend();
      showToast(`Route: ${next === "automatic" ? "Hybrid Auto" : next === "local" ? "Local Only" : "Cloud"}`);
    } catch {
      /* ignore */
    }
  };

  const handleNewChat = async () => {
    stopSpeech();
    try {
      await fetch(`${API_BASE}/api/history/clear`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: "default" }),
      });
    } catch {
      /* ignore */
    }
    setConversation([]);
    setExpandedToolsMsgIdx(null);
    inputRef.current?.focus();
  };

  const pendingCount = tasks.filter((t) => t.status !== "done").length;
  const activeJobsCount = jobs.filter((j) => j.status === "running" || j.status === "queued").length;
  const cpuPct = telemetry?.cpu_percent ?? 0;
  const ramPct = telemetry?.memory_percent ?? 0;
  const diskPct = telemetry?.disk_percent ?? 0;
  const gpuPct = connectivity?.gpu?.util_percent ?? 0;
  const netState = connectivity?.internet_online ? "CLOUD" : "OFFLINE";

  return (
    <div className="mesh-app" data-theme={theme}>
      {/* Live 3D Dotted Agent Mesh Canvas */}
      <AgentMeshCanvas
        orbState={orbState}
        activeTools={liveTools}
        audioLevel={audioLevel}
        onSelectNode={(node) => {
          if (node.role === "LAPTOP") setShowCommandCenter(true);
          else if (node.role === "ROUTER") setShowSettings(true);
          else if (node.role === "VOICE") handleMicClick();
          else setShowCommandCenter(true);
        }}
      />

      {/* Top-Left HUD Header matching Agent Mesh */}
      <div className="mesh-hud" id="hud">
        <h1>
          <i className={backendOnline ? "on" : ""} />
          SI · Operator <em>Personal Mesh</em>
        </h1>
        <div className="mesh-tally">
          <b>{toolCount}</b> tools · <b>{orbState === "thinking" ? "1" : "0"}</b> executing
          <br />
          <b>{activeModel.replace(":latest", "")}</b> · <b>{netState.toLowerCase()}</b> ·{" "}
          <b>{activity.length}</b> ops logged
        </div>
      </div>

      {/* 5 Stage Column Headers across the top canvas */}
      <div className="mesh-stages">
        <div className="stage-col">
          <b>1. Understand</b>
          <span>{recognitionLanguage} · {memories.length} mem · {brainData?.stats?.skills_count ?? 0} skills</span>
        </div>
        <div className="stage-col">
          <b>2. Route</b>
          <span>{operationMode} · {activeProvider}</span>
        </div>
        <div className="stage-col">
          <b>3. Execute</b>
          <span>{toolCount} tools · {pendingCount} tasks</span>
        </div>
        <div className="stage-col">
          <b>4. Verify</b>
          <span>{!pcControlArmed ? "safe" : fullApproval ? "full-auto" : "guarded"} · {approvals.length} gate</span>
        </div>
        <div className="stage-col">
          <b>5. Deliver</b>
          <span>{whisperReady ? "whisper" : "web"} · {piperReady?.english ? "piper" : "tts"}</span>
        </div>
      </div>

      {/* Top-Right Subtle Utility Controls */}
      <div className="mesh-top-actions">
        {(orbState === "thinking" || orbState === "speaking") && (
          <button type="button" className="mesh-btn stop" onClick={handleEmergencyStop}>
            ■ Stop
          </button>
        )}
        {conversation.length > 0 && (
          <button
            type="button"
            className={`mesh-btn ${chatExpanded ? "on" : ""}`}
            onClick={() => setChatExpanded(!chatExpanded)}
            title="Toggle Chat Overlay to inspect full Agent Mesh"
          >
            {chatExpanded ? "Mesh View" : `Chat (${conversation.length})`}
          </button>
        )}
        <button
          type="button"
          className={`mesh-btn ${showCommandCenter ? "on" : ""}`}
          onClick={() => setShowCommandCenter(!showCommandCenter)}
        >
          Hub {pendingCount > 0 ? `(${pendingCount})` : ""}
        </button>
        <button type="button" className="mesh-btn" onClick={handleNewChat}>
          New
        </button>
        <button type="button" className="mesh-btn" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
          {theme === "dark" ? "Light" : "Dark"}
        </button>
        <button type="button" className="mesh-btn" onClick={() => setShowSettings(true)}>
          Settings
        </button>
      </div>

      {/* Left Slim Roster Rail matching reference UI */}
      <aside className="mesh-roster" aria-label="SI Agent Roster">
        <div className="roster-grp">
          <h2>
            <i style={{ background: "#d6dee8" }} />
            Understand <span>LANG</span>
          </h2>
          <div className="roster-row">
            <span className="dot-mini" style={{ borderColor: "#d6dee8" }} />
            <span className="nm">A1</span>
            <span className="st">{orbState === "thinking" ? "PARSE" : "READY"} {recognitionLanguage.toUpperCase()}</span>
            <span className="bar"><i style={{ width: `${Math.min(100, 28 + memories.length * 6)}%`, background: "#7c8594" }} /></span>
          </div>
        </div>

        <div className="roster-grp">
          <h2>
            <i style={{ background: "#9db6cc" }} />
            Route <span>{activeProvider.toUpperCase()}</span>
          </h2>
          <button
            type="button"
            className="roster-row roster-row-btn"
            onClick={() => switchModel(localModel && localModel !== "auto" ? `ollama:${localModel}` : "local")}
            title="Switch to Local Ollama"
          >
            <span className="dot-mini" style={{ borderColor: "#9db6cc" }} />
            <span className="nm">A2</span>
            <span className="st">{connectivity?.ollama_online ? "LOCAL" : "DOWN"} {localModel}</span>
            <span className="bar"><i style={{ width: `${connectivity?.ollama_online ? 72 : 12}%`, background: "#9db6cc" }} /></span>
          </button>
          <button
            type="button"
            className="roster-row roster-row-btn"
            onClick={() => switchModel(cloudModel && cloudModel !== "auto" ? cloudModel : "gemini-3.5-flash-lite")}
            title="Switch to Gemini Cloud"
          >
            <span className="dot-mini" style={{ borderColor: "#9db6cc" }} />
            <span className="nm">A3</span>
            <span className="st">{connectivity?.gemini_available ? "CLOUD" : "OFF"} Gemini</span>
            <span className="bar"><i style={{ width: `${connectivity?.gemini_available ? 64 : 8}%`, background: "#7c8594" }} /></span>
          </button>
        </div>

        <div className="roster-grp">
          <h2>
            <i style={{ background: "#9ec4b8" }} />
            Execute <span>PC</span>
          </h2>
          <div className="roster-row">
            <span className="dot-mini" style={{ borderColor: "#9ec4b8" }} />
            <span className="nm">A4</span>
            <span className="st">{orbState === "thinking" ? "EXEC" : "IDLE"} Compute</span>
            <span className="bar"><i style={{ width: `${cpuPct}%`, background: cpuPct > 85 ? "#e09f50" : "#9ec4b8" }} /></span>
          </div>
          <div className="roster-row">
            <span className="dot-mini" style={{ borderColor: "#9ec4b8" }} />
            <span className="nm">A5</span>
            <span className="st">MEM Memory</span>
            <span className="bar"><i style={{ width: `${ramPct}%`, background: ramPct > 88 ? "#e09f50" : "#7c8594" }} /></span>
          </div>
          <div className="roster-row">
            <span className="dot-mini" style={{ borderColor: "#9ec4b8" }} />
            <span className="nm">A6</span>
            <span className="st">DISK Storage</span>
            <span className="bar"><i style={{ width: `${diskPct}%`, background: "#7c8594" }} /></span>
          </div>
        </div>

        <div className="roster-grp">
          <h2>
            <i style={{ background: "#b4aac8" }} />
            Verify <span>SAFE</span>
          </h2>
          <div className="roster-row">
            <span className="dot-mini" style={{ borderColor: "#b4aac8" }} />
            <span className="nm">A7</span>
            <span className="st">{!pcControlArmed ? "SAFE" : approvals.length > 0 ? "GATE" : fullApproval ? "FULL" : "GUARD"} Trust</span>
            <span className="bar"><i style={{ width: `${approvals.length > 0 ? 85 : fullApproval ? 92 : 48}%`, background: approvals.length > 0 ? "#e09f50" : "#b4aac8" }} /></span>
          </div>
        </div>

        <div className="roster-grp">
          <h2>
            <i style={{ background: "#c8ab9e" }} />
            Deliver <span>VOICE</span>
          </h2>
          <div className="roster-row">
            <span className="dot-mini" style={{ borderColor: "#c8ab9e" }} />
            <span className="nm">A8</span>
            <span className="st">{orbState === "speaking" ? "SPEAK" : isVoiceActive ? "LISTEN" : "READY"} Audio</span>
            <span className="bar"><i style={{ width: `${orbState === "speaking" ? Math.round(audioLevel * 100) : 42}%`, background: "#c8ab9e" }} /></span>
          </div>
        </div>

        {/* Single-Command Laptop Micro-Grid */}
        <div className="roster-grp" style={{ marginTop: "6px" }}>
          <h2>
            <i style={{ background: "#cfd9e4" }} />
            1-Command <span>LAPTOP</span>
          </h2>
          <div className="roster-macros">
            {QUICK_LAPTOP_MACROS.map((m) => (
              <button
                key={m.label}
                type="button"
                className="roster-macro-btn"
                onClick={() => handleLaptopCommand(m.payload)}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>
      </aside>

      {toastMsg && <div className="mesh-toast">{toastMsg}</div>}

      {/* Center-Right Floating Glass Conversation + Command Bar */}
      <main className="mesh-chat-stage">
        {approvals.length > 0 && (
          <div className="mesh-approvals">
            {approvals.length > 1 && (
              <div className="mesh-approval-bar">
                <span>{approvals.length} PENDING CONFIRMATIONS</span>
                <button
                  type="button"
                  className="mesh-btn on"
                  disabled={Boolean(decidingApprovalId)}
                  onClick={handleApproveAll}
                >
                  {decidingApprovalId === "__all__" ? "Approving..." : "Approve All + Full Auto"}
                </button>
              </div>
            )}
            {approvals.map((app) => {
              const busy = decidingApprovalId === app.id || decidingApprovalId === "__all__";
              const targetPreview = formatToolTarget(app.args);
              return (
                <div key={app.id} className="mesh-approval-card" role="alert">
                  <div className="approval-top">
                    <div className="approval-id">
                      <span className="approval-dot" />
                      <span className="approval-badge">APPROVAL GATE</span>
                      <span className="approval-tool">{app.tool_name}</span>
                    </div>
                    <span className={`approval-risk risk-${(app.risk_level || "high").toLowerCase()}`}>
                      {(app.risk_level || "HIGH").toUpperCase()}
                    </span>
                  </div>
                  <p className="approval-reason">{app.reason}</p>
                  {targetPreview && (
                    <div className="approval-args-box" title={JSON.stringify(app.args || {})}>
                      <span className="args-lbl">TARGET</span>
                      <code>{targetPreview}</code>
                    </div>
                  )}
                  <div className="approval-btns">
                    <button
                      type="button"
                      className="mesh-btn approval-accept"
                      disabled={busy}
                      onClick={() => handleDecision(app.id, true, false)}
                    >
                      {busy ? "Running..." : "✓ Approve & Run"}
                    </button>
                    <button
                      type="button"
                      className="mesh-btn approval-full"
                      disabled={busy}
                      onClick={() => handleDecision(app.id, true, true)}
                      title="Approve this command and enable seamless Full Approval mode"
                    >
                      ⚡ Approve + Full Auto
                    </button>
                    <button
                      type="button"
                      className="mesh-btn approval-deny"
                      disabled={busy}
                      onClick={() => handleDecision(app.id, false, false)}
                    >
                      ✕ Deny
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {chatExpanded && (conversation.length > 0 || orbState === "thinking") && (
          <section className="mesh-feed" aria-label="Conversation">
            {conversation.map((msg, idx) => (
              <div key={idx} className={`mesh-msg ${msg.sender}`}>
                {msg.sender === "user" ? (
                  <div className="mesh-user-bubble">{msg.text}</div>
                ) : msg.sender === "system-error" ? (
                  <div className="mesh-err-bubble">{msg.text}</div>
                ) : (
                  <div className="mesh-si-card">
                    <div className="mesh-si-meta">
                      <span>
                        SI // {(msg.model || "core").replace(":latest", "")}
                        {msg.privacy_level ? ` · ${String(msg.privacy_level).toUpperCase()}` : ""}
                        {msg.telemetry?.latency_ms ? ` · ${msg.telemetry.latency_ms}ms` : ""}
                        {msg.response_language ? ` · ${msg.response_language}` : ""}
                      </span>
                      <button
                        type="button"
                        className="tiny-action-link"
                        onClick={() => (orbState === "speaking" ? stopSpeech() : speakResponse(msg.text))}
                      >
                        {orbState === "speaking" ? "Stop" : "Speak"}
                      </button>
                    </div>
                    <div className="mesh-si-body">
                      <MarkdownView text={msg.text} />
                    </div>
                    {msg.routing_explanation && (
                      <div className="si-route-note" title="Routing policy decision">
                        {msg.routing_explanation}
                      </div>
                    )}
                    {Array.isArray(msg.actions) &&
                      msg.actions.some((a) => a.screenshot_url || a.download_url) && (
                        <div className="si-artifacts-strip">
                          {msg.actions.map((act, i) => (
                            <div key={i}>
                              {act.screenshot_url && (
                                <a href={`${API_BASE}${act.screenshot_url}`} target="_blank" rel="noopener noreferrer">
                                  <img src={`${API_BASE}${act.screenshot_url}`} alt="Screenshot" className="si-shot-thumb" />
                                </a>
                              )}
                              {act.download_url && (
                                <a href={`${API_BASE}${act.download_url}`} target="_blank" rel="noopener noreferrer" className="mesh-btn">
                                  Download {act.args?.filename || "File"}
                                </a>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    {Array.isArray(msg.actions) && msg.actions.length > 0 && (
                      <div className="mesh-exec-card done">
                        <button
                          type="button"
                          className="exec-summary-btn"
                          onClick={() => setExpandedToolsMsgIdx(expandedToolsMsgIdx === idx ? null : idx)}
                        >
                          <span className="exec-summary-left">
                            <span className={`exec-dot ${msg.actions.every((a) => a.ok) ? "ok" : "warn"}`} />
                            <strong>
                              {msg.actions.filter((a) => a.ok).length}/{msg.actions.length} step
                              {msg.actions.length > 1 ? "s" : ""} executed
                            </strong>
                            <span className="exec-tool-pills">
                              {msg.actions.slice(0, 3).map((a, i) => (
                                <span key={i} className={`exec-pill ${a.ok ? "ok" : "err"}`}>
                                  {a.ok ? "✓" : "✕"} {a.tool}
                                </span>
                              ))}
                              {msg.actions.length > 3 && <span className="exec-pill">+{msg.actions.length - 3}</span>}
                            </span>
                          </span>
                          <span className="exec-chevron">{expandedToolsMsgIdx === idx ? "Hide ▴" : "Details ▾"}</span>
                        </button>
                        {expandedToolsMsgIdx === idx && (
                          <div className="exec-steps-list">
                            {msg.actions.map((a, i) => {
                              const argLine = formatToolTarget(a.args);
                              return (
                                <div key={i} className={`exec-step-row ${a.ok ? "ok" : "err"}`}>
                                  <span className="exec-step-icon">{a.ok ? "✓" : "✕"}</span>
                                  <div className="exec-step-main">
                                    <div className="exec-step-head">
                                      <span className="exec-step-tool">{a.tool}</span>
                                      {argLine && <code className="exec-step-args">{argLine}</code>}
                                    </div>
                                    <div className="exec-step-summary">{a.summary}</div>
                                    {a.verification?.evidence && (
                                      <div className={`si-verify-pill ${a.verification.verified ? "ok" : "warn"}`}>
                                        {a.verification.verified ? "✓ Verified:" : "⚠ Check:"} {a.verification.evidence}
                                      </div>
                                    )}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}

            {orbState === "thinking" && (
              <div className="mesh-msg si">
                <div className="mesh-exec-card live">
                  <div className="exec-live-head">
                    <div className="exec-live-title">
                      <span className="exec-pulse-dot" />
                      <span>SI OPERATOR · EXECUTING</span>
                      <span className="exec-live-model">{activeModel.replace(":latest", "")}</span>
                    </div>
                    <button type="button" className="mesh-btn stop" onClick={handleEmergencyStop}>
                      ■ Stop
                    </button>
                  </div>

                  <div className="exec-phase-rail">
                    <span className={`phase-chip ${liveTools.length === 0 && !streamingText ? "active" : "done"}`}>
                      1. Understand
                    </span>
                    <span className={`phase-chip ${liveTools.some((t) => t.status === "running") ? "active" : liveTools.length > 0 ? "done" : ""}`}>
                      2. Execute Tools {liveTools.length > 0 ? `(${liveTools.length})` : ""}
                    </span>
                    <span className={`phase-chip ${streamingText ? "active" : ""}`}>
                      3. Respond
                    </span>
                  </div>

                  {liveStatus && <div className="exec-live-status">{liveStatus}</div>}
                  {liveRouteInfo?.explanation && (
                    <div className="si-route-note">
                      {liveRouteInfo.privacyLevel ? `[${liveRouteInfo.privacyLevel.toUpperCase()}] ` : ""}
                      {liveRouteInfo.explanation}
                    </div>
                  )}

                  {liveTools.length > 0 && (
                    <div className="exec-steps-list">
                      {liveTools.map((lt, i) => {
                        const argLine = formatToolTarget(lt.args);
                        return (
                          <div key={i} className={`exec-step-row ${lt.status}`}>
                            <span className="exec-step-icon">
                              {lt.status === "ok" ? "✓" : lt.status === "err" ? "✕" : "◌"}
                            </span>
                            <div className="exec-step-main">
                              <div className="exec-step-head">
                                <span className="exec-step-tool">{lt.tool}</span>
                                {argLine && <code className="exec-step-args">{argLine}</code>}
                              </div>
                              {lt.summary && <div className="exec-step-summary">{lt.summary}</div>}
                              {lt.verification?.evidence && (
                                <div className={`si-verify-pill ${lt.verification.verified ? "ok" : "warn"}`}>
                                  {lt.verification.verified ? "✓ Verified:" : "⚠ Check:"} {lt.verification.evidence}
                                </div>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {streamingText && (
                    <div className="mesh-si-body" style={{ marginTop: "8px" }}>
                      <MarkdownView text={streamingText} />
                    </div>
                  )}
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </section>
        )}

        {/* Quick Chips when idle */}
        {conversation.length === 0 && orbState !== "thinking" && (
          <div className="mesh-quick-chips">
            {QUICK_PROMPTS.map((q) => (
              <button key={q} type="button" className="mesh-chip" onClick={() => handleSubmit(q)}>
                {q}
              </button>
            ))}
          </div>
        )}

        {/* Sleek Monospace/Glass Command Bar */}
        <form
          className="mesh-composer"
          onSubmit={(e) => {
            e.preventDefault();
            handleSubmit();
          }}
        >
          <button
            type="button"
            className={`mesh-mic ${isVoiceActive ? "listening" : ""}`}
            onClick={handleMicClick}
            title="Speak (English / Hindi / Hinglish)"
          >
            <svg viewBox="0 0 24 24" fill="currentColor" width="14" height="14">
              <path d="M12 14c1.66 0 3-1.34 3-3V5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3z" />
              <path d="M17 11c0 2.76-2.24 5-5 5s-5-2.24-5-5H5c0 3.53 2.61 6.43 6 6.92V21h2v-3.08c3.39-.49 6-3.39 6-6.92h-2z" />
            </svg>
          </button>

          <input
            ref={inputRef}
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder="Command SI in English, Hindi, or Hinglish (Ctrl+K) — e.g. 'Brightness 60%', 'VS Code kholo'..."
            className="mesh-input"
            disabled={orbState === "thinking"}
          />

          <select
            aria-label="Select AI Model"
            value={availableModels.includes(preferredModel) ? preferredModel : "auto"}
            onChange={(e) => switchModel(e.target.value)}
            className="mesh-model-select"
            title="Switch active AI model"
            disabled={orbState === "thinking"}
          >
            {availableModels.map((m) => (
              <option key={m} value={m}>
                {formatModelLabel(m)}
              </option>
            ))}
          </select>

          <button type="button" className="mesh-btn" onClick={cycleOperationMode} title="Cycle Mode">
            {operationMode === "automatic" ? "AUTO" : operationMode.toUpperCase()}
          </button>

          <button type="button" className="mesh-btn" disabled={!inputText.trim()} onClick={handleRunInBackground}>
            BG
          </button>

          <button type="submit" className="mesh-send" disabled={!inputText.trim() || orbState === "thinking"}>
            {orbState === "thinking" ? "..." : "RUN"}
          </button>
        </form>
      </main>

      {/* Bottom Telemetry & Control Dock matching #ctl in reference UI */}
      <footer className="mesh-ctl" id="ctl">
        <div className="ctl-group">
          <span className="ctl-lbl">Trust</span>
          <div className="ctl-seg">
            <button
              type="button"
              className={pcControlArmed && fullApproval ? "on" : ""}
              onClick={() => handleSetTrustMode("full")}
              title="Full Approval — SI executes tasks seamlessly without interrupting"
            >
              Full
            </button>
            <button
              type="button"
              className={pcControlArmed && !fullApproval ? "on" : ""}
              onClick={() => handleSetTrustMode("guarded")}
              title="Guarded — Confirm installs, closes, deletes, and risky terminal commands"
            >
              Guard
            </button>
            <button
              type="button"
              className={!pcControlArmed ? "on" : ""}
              onClick={() => handleSetTrustMode("safe")}
              title="Safe Read-Only Mode"
            >
              Safe
            </button>
          </div>
        </div>

        <div className="ctl-group">
          <span className="ctl-lbl">Voice</span>
          <div className="ctl-seg">
            <button type="button" className={voiceMode === "manual" ? "on" : ""} onClick={() => setVoiceMode("manual")}>
              1×
            </button>
            <button type="button" className={voiceMode === "handsfree" ? "on" : ""} onClick={() => setVoiceMode("handsfree")}>
              Live
            </button>
            <button type="button" className={voiceMode === "wakeword" ? "on" : ""} onClick={() => setVoiceMode("wakeword")}>
              Hey SI
            </button>
            <button
              type="button"
              className={ttsEnabled ? "on" : ""}
              onClick={() => {
                if (ttsEnabled) stopSpeech();
                setTtsEnabled(!ttsEnabled);
              }}
              title="Toggle Voice Output"
            >
              {ttsEnabled ? "🔊" : "🔇"}
            </button>
          </div>
        </div>

        <div className="ctl-stats">
          <div className="m">
            <u>CPU</u>
            <b>{cpuPct}%</b>
          </div>
          <div className="m">
            <u>RAM</u>
            <b>{ramPct}%</b>
          </div>
          <div className="m">
            <u>GPU</u>
            <b>{gpuPct}%</b>
          </div>
          <div className="m">
            <u>DISK</u>
            <b>{diskPct}%</b>
          </div>
          <div className="m">
            <u>TASKS</u>
            <b>{pendingCount}/{tasks.length}</b>
          </div>
          <div className="m">
            <u>JOBS</u>
            <b>{activeJobsCount}</b>
          </div>
        </div>

        <div className="ctl-note">
          {insights[0]?.title
            ? `${insights[0].title} — ${insights[0].detail}`
            : "Move cursor near mesh nodes to inspect · click A4/A5 for controls · Ctrl+K to command."}
        </div>
      </footer>

      {/* Operator Hub Drawer */}
      <CommandCenterDrawer
        open={showCommandCenter}
        onClose={() => setShowCommandCenter(false)}
        tasks={tasks}
        notes={notes}
        routines={routines}
        memories={memories}
        brainData={brainData}
        onTrainBrain={async () => {
          const r = await fetch(`${API_BASE}/api/brain/train`, { method: "POST" });
          if (r.ok) {
            const d = await r.json();
            setBrainData({ stats: d.stats, skills: d.skills, lessons: d.lessons });
            showToast(`Brain trained: ${d.skills_count} skills (${d.newly_mined} newly mined)`);
          }
        }}
        onDeleteBrainSkill={async (id) => {
          const r = await fetch(`${API_BASE}/api/brain/skills/${id}`, { method: "DELETE" });
          if (r.ok) {
            const d = await r.json();
            setBrainData({ stats: d.stats, skills: d.skills, lessons: d.lessons });
          }
        }}
        jobs={jobs}
        plans={plans}
        files={files}
        telemetry={telemetry}
        intelTelemetry={intelTelemetry}
        privacyPolicy={privacyPolicy}
        ollama={
          connectivity
            ? {
                online: connectivity.ollama_online,
                models: (connectivity.installed_models || []).map((m) => m.name),
              }
            : null
        }
        gpu={connectivity?.gpu || null}
        cacheStats={cacheStats}
        activity={activity}
        apiBase={API_BASE}
        onLaptopCommand={handleLaptopCommand}
        onAddTask={async (p) => {
          const r = await fetch(`${API_BASE}/api/tasks`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(p),
          });
          if (r.ok) setTasks((await r.json()).tasks || []);
        }}
        onToggleTask={async (id, status) => {
          const r = await fetch(`${API_BASE}/api/tasks/${id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status }),
          });
          if (r.ok) setTasks((await r.json()).tasks || []);
        }}
        onDeleteTask={async (id) => {
          const r = await fetch(`${API_BASE}/api/tasks/${id}`, { method: "DELETE" });
          if (r.ok) setTasks((await r.json()).tasks || []);
        }}
        onDeleteNote={async (id) => {
          const r = await fetch(`${API_BASE}/api/notes/${id}`, { method: "DELETE" });
          if (r.ok) setNotes((await r.json()).notes || []);
        }}
        onAddMemory={async (p) => {
          const r = await fetch(`${API_BASE}/api/memories`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(p),
          });
          if (r.ok) setMemories((await r.json()).memories || []);
        }}
        onDeleteMemory={async (id) => {
          const r = await fetch(`${API_BASE}/api/memories/${id}`, { method: "DELETE" });
          if (r.ok) setMemories((await r.json()).memories || []);
        }}
        onCancelJob={async (id) => {
          const r = await fetch(`${API_BASE}/api/jobs/${id}/cancel`, { method: "POST" });
          if (r.ok) setJobs((await r.json()).jobs || []);
        }}
        onRetryJob={async (id) => {
          const r = await fetch(`${API_BASE}/api/jobs/${id}/retry`, { method: "POST" });
          if (r.ok) setJobs((await r.json()).jobs || []);
        }}
        onPausePlan={async (pid) => {
          const r = await fetch(`${API_BASE}/api/plans/${pid}/pause`, { method: "POST" });
          if (r.ok) setPlans((await r.json()).plans || []);
        }}
        onResumePlan={async (pid) => {
          const r = await fetch(`${API_BASE}/api/plans/${pid}/resume`, { method: "POST" });
          if (r.ok) setPlans((await r.json()).plans || []);
        }}
        onCancelPlan={async (pid) => {
          const r = await fetch(`${API_BASE}/api/plans/${pid}/cancel`, { method: "POST" });
          if (r.ok) setPlans((await r.json()).plans || []);
        }}
        onRunRoutine={async (routine) => {
          setShowCommandCenter(false);
          await handleSubmit(routine.prompt);
        }}
        onCreateRoutine={async (p) => {
          const r = await fetch(`${API_BASE}/api/routines`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(p),
          });
          if (r.ok) setRoutines((await r.json()).routines || []);
        }}
        isBusy={orbState === "thinking"}
      />

      {/* Hybrid AI, Language & Voice Settings Modal */}
      <ProviderSettingsModal
        open={showSettings}
        onClose={() => setShowSettings(false)}
        apiBase={API_BASE}
        connectivity={connectivity}
        telemetry={telemetry}
        activeModel={activeModel}
        activeProvider={activeProvider}
        operationMode={operationMode}
        setOperationMode={setOperationMode}
        privacyPolicy={privacyPolicy}
        setPrivacyPolicy={setPrivacyPolicy}
        preferredProvider={preferredProvider}
        setPreferredProvider={setPreferredProvider}
        localModel={localModel}
        setLocalModel={setLocalModel}
        cloudModel={cloudModel}
        setCloudModel={setCloudModel}
        ollamaBaseUrl={ollamaBaseUrl}
        setOllamaBaseUrl={setOllamaBaseUrl}
        openaiCompatUrl={openaiCompatUrl}
        setOpenaiCompatUrl={setOpenaiCompatUrl}
        openaiCompatModel={openaiCompatModel}
        setOpenaiCompatModel={setOpenaiCompatModel}
        hasServerKey={hasServerKey}
        voiceId={voiceId}
        setVoiceId={setVoiceId}
        voiceSpeed={voiceSpeed}
        setVoiceSpeed={setVoiceSpeed}
        voicePresets={voicePresets}
        recognitionLanguage={recognitionLanguage}
        setRecognitionLanguage={setRecognitionLanguage}
        responseLanguage={responseLanguage}
        setResponseLanguage={setResponseLanguage}
        voiceLanguage={voiceLanguage}
        setVoiceLanguage={setVoiceLanguage}
        sttEngine={sttEngine}
        setSttEngine={setSttEngine}
        voiceMode={voiceMode}
        setVoiceMode={setVoiceMode}
        whisperReady={whisperReady}
        piperReady={piperReady}
        onTestVoice={speakResponse}
        onSaved={checkBackend}
      />
    </div>
  );
}
