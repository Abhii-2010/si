import { useState, useEffect, useRef, useCallback } from "react";
import SIOrb from "./components/SIOrb";
import SIAnimatedAIWallpaper from "./components/SIAnimatedAIWallpaper";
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
  "Capture my screen",
  "Meri latest PDF find kar",
  "Chrome kholo",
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

  const [conversation, setConversation] = useState([
    {
      sender: "si",
      text: "SI Personal Computer Operator online. Desktop control, memory, browser automation, and multi-model routing are armed.",
      time: formatTime(),
      actions: [],
      model: "si-core",
    },
  ]);

  const [tasks, setTasks] = useState([]);
  const [notes, setNotes] = useState([]);
  const [routines, setRoutines] = useState([]);
  const [memories, setMemories] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [files, setFiles] = useState({ outputs: [], screenshots: [] });
  const [insights, setInsights] = useState([]);
  const [activity, setActivity] = useState([]);
  const [telemetry, setTelemetry] = useState(null);
  const [connectivity, setConnectivity] = useState(null);
  const [cacheStats, setCacheStats] = useState(null);

  const [operationMode, setOperationMode] = useState("automatic");
  const [preferredProvider, setPreferredProvider] = useState("auto");
  const [localModel, setLocalModel] = useState("qwen3:4b");
  const [cloudModel, setCloudModel] = useState("gemini-3.5-flash");
  const [ollamaBaseUrl, setOllamaBaseUrl] = useState("http://127.0.0.1:11434/v1");
  const [openaiCompatUrl, setOpenaiCompatUrl] = useState("");
  const [openaiCompatModel, setOpenaiCompatModel] = useState("");
  const [activeProvider, setActiveProvider] = useState("ollama");

  const [liveStatus, setLiveStatus] = useState("");
  const [liveTools, setLiveTools] = useState([]);
  const [streamingText, setStreamingText] = useState("");

  const [isVoiceActive, setIsVoiceActive] = useState(false);
  const [voiceSupported, setVoiceSupported] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [voiceMode, setVoiceMode] = useState("manual"); // "manual" | "handsfree" | "wakeword"
  const [voiceId, setVoiceId] = useState("ava");
  const [voiceSpeed, setVoiceSpeed] = useState(0.94);
  const [recognitionLanguage, setRecognitionLanguage] = useState("auto");
  const [responseLanguage, setResponseLanguage] = useState("match_user");
  const [voiceLanguage, setVoiceLanguage] = useState("auto");
  const [sttEngine, setSttEngine] = useState("whisper");
  const [whisperReady, setWhisperReady] = useState(false);
  const [piperReady, setPiperReady] = useState({ english: false, hindi: false });
  const [voicePresets, setVoicePresets] = useState([
    { id: "ava", label: "Ava / Swara / Neerja — Warm & Soft Female (Recommended)" },
    { id: "emma", label: "Emma — Gentle & Natural Female" },
    { id: "jenny", label: "Jenny — Friendly & Conversational" },
    { id: "sonia", label: "Sonia — Soft British Female" },
    { id: "andrew", label: "Andrew / Madhur — Calm Male" },
  ]);

  const [pcControlArmed, setPcControlArmed] = useState(true);
  const [toolCount, setToolCount] = useState(42);
  const [preferredModel, setPreferredModel] = useState("auto");
  const [activeModel, setActiveModel] = useState("qwen3:4b");
  const [hasServerKey, setHasServerKey] = useState(false);
  const [backendOnline, setBackendOnline] = useState(false);
  const [apiErrorMessage, setApiErrorMessage] = useState("");

  const [showSettings, setShowSettings] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [showCommandCenter, setShowCommandCenter] = useState(false);
  const [expandedActionsKey, setExpandedActionsKey] = useState(null);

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

  useEffect(() => {
    voiceModeRef.current = voiceMode;
  }, [voiceMode]);

  useEffect(() => {
    ttsEnabledRef.current = ttsEnabled;
  }, [ttsEnabled]);

  useEffect(() => {
    voiceIdRef.current = voiceId;
  }, [voiceId]);

  useEffect(() => {
    voiceSpeedRef.current = voiceSpeed;
  }, [voiceSpeed]);

  useEffect(() => {
    connectivityRef.current = connectivity;
  }, [connectivity]);

  useEffect(() => {
    voiceLanguageRef.current = voiceLanguage;
  }, [voiceLanguage]);

  useEffect(() => {
    recognitionLanguageRef.current = recognitionLanguage;
  }, [recognitionLanguage]);

  useEffect(() => {
    sttEngineRef.current = sttEngine;
  }, [sttEngine]);

  useEffect(() => {
    whisperReadyRef.current = whisperReady;
  }, [whisperReady]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("si_theme", theme);
  }, [theme]);

  const syncDashboardData = useCallback(async () => {
    try {
      const [histRes, taskRes, noteRes, routRes, memRes, jobRes, appRes, fileRes, actRes, insRes] =
        await Promise.all([
          fetch(`${API_BASE}/api/history`),
          fetch(`${API_BASE}/api/tasks`),
          fetch(`${API_BASE}/api/notes`),
          fetch(`${API_BASE}/api/routines`),
          fetch(`${API_BASE}/api/memories`),
          fetch(`${API_BASE}/api/jobs`),
          fetch(`${API_BASE}/api/approvals`),
          fetch(`${API_BASE}/api/files`),
          fetch(`${API_BASE}/api/activity`),
          fetch(`${API_BASE}/api/insights`),
        ]);

      if (histRes.ok) {
        const h = await histRes.json();
        if (Array.isArray(h.messages) && h.messages.length > 0) {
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
      if (jobRes.ok) setJobs((await jobRes.json()).jobs || []);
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
        if (data.active_provider) setActiveProvider(data.active_provider);
        if (data.preferred_model) setPreferredModel(data.preferred_model);
        if (data.operation_mode) setOperationMode(data.operation_mode);
        if (data.preferred_provider) setPreferredProvider(data.preferred_provider);
        if (data.local_model) setLocalModel(data.local_model);
        if (data.cloud_model) setCloudModel(data.cloud_model);
        if (data.ollama_base_url) setOllamaBaseUrl(data.ollama_base_url);
        if (typeof data.openai_compat_url === "string") setOpenaiCompatUrl(data.openai_compat_url);
        if (typeof data.openai_compat_model === "string") setOpenaiCompatModel(data.openai_compat_model);
        if (typeof data.pc_control_armed === "boolean") setPcControlArmed(data.pc_control_armed);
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

  const submitAudioToWhisper = useCallback(async (wavBlob) => {
    if (!wavBlob || wavBlob.size < 2000) {
      setOrbState("idle");
      return;
    }
    setOrbState("thinking");
    setLiveStatus("Transcribing speech locally (Whisper.cpp)...");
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

  const speakBrowserFallback = useCallback(
    (text) => {
      if (!window.speechSynthesis) {
        setOrbState("idle");
        if (voiceModeRef.current !== "manual" && recognitionRef.current) {
          setTimeout(startVoiceCapture, 350);
        }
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
        const wave = 0.3 + Math.random() * 0.45 + Math.sin(Date.now() * 0.008) * 0.08;
        setAudioLevel(Math.max(0, Math.min(1, wave)));
      }, 80);

      const finish = () => {
        if (audioIntervalRef.current) clearInterval(audioIntervalRef.current);
        setAudioLevel(0);
        setOrbState("idle");
        if (voiceModeRef.current !== "manual" && recognitionRef.current) {
          setTimeout(startVoiceCapture, 400);
        }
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
        if (voiceModeRef.current !== "manual") {
          setTimeout(startVoiceCapture, 350);
        }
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
            const wave = 0.28 + Math.sin(Date.now() * 0.01) * 0.22 + Math.random() * 0.15;
            setAudioLevel(Math.max(0, Math.min(1, wave)));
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
          if (voiceModeRef.current !== "manual" && recognitionRef.current) {
            setTimeout(startVoiceCapture, 400);
          }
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

  // Initialize Speech Recognition (with Wake-Word support)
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
      const transcript = Array.from(event.results)
        .map((r) => r[0].transcript)
        .join("");
      voiceTranscriptRef.current = transcript;
      if (voiceModeRef.current !== "wakeword") {
        setInputText(transcript);
      }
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
          // Wake word spoken without command -> speak ready and re-listen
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

  // Global keyboard shortcuts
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
  }, [conversation, orbState]);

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

    setConversation((prev) => [...prev, { sender: "user", text: query, time: formatTime() }]);
    setInputText("");
    setOrbState("thinking");
    setApiErrorMessage("");
    setLiveStatus("Analyzing directive...");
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

      if (!res.ok || !res.body) {
        throw new Error(`HTTP ${res.status}`);
      }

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
          const dataLine = block
            .split("\n")
            .find((l) => l.startsWith("data: "));
          if (!dataLine) continue;
          let ev;
          try {
            ev = JSON.parse(dataLine.slice(6));
          } catch {
            continue;
          }

          if (ev.type === "status") {
            setLiveStatus(ev.message || "Processing...");
          } else if (ev.type === "chunk") {
            setStreamingText((prev) => prev + (ev.delta || ""));
          } else if (ev.type === "tool_start") {
            setStreamingText("");
            setLiveTools((prev) => [...prev, { tool: ev.tool, status: "running" }]);
            setLiveStatus(`Executing ${ev.tool}...`);
          } else if (ev.type === "tool_result") {
            const act = ev.action;
            setLiveTools((prev) => {
              const copy = [...prev];
              const idx = copy.findIndex((x) => x.tool === act.tool && x.status === "running");
              if (idx >= 0) copy[idx] = { ...act, status: act.ok ? "ok" : "err" };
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
            setLiveTools([]);
            setStreamingText("");
            setConversation((prev) => [
              ...prev,
              {
                sender: "si",
                text: ev.response,
                model: ev.model || activeModel,
                route_tier: ev.route_tier,
                response_language: ev.response_language,
                duration_ms: ev.duration_ms,
                actions: ev.actions || [],
                time: formatTime(),
              },
            ]);
            fetch(`${API_BASE}/api/files`).then((r) => (r.ok ? r.json() : null)).then((f) => f && setFiles(f));
            speakResponse(ev.response);
          } else if (ev.type === "error") {
            applySnapshot(ev);
            setLiveStatus("");
            setLiveTools([]);
            const errText = ev.error || "Execution error.";
            setApiErrorMessage(errText);
            setConversation((prev) => [
              ...prev,
              { sender: "system-error", text: errText, time: formatTime() },
            ]);
            setOrbState("idle");
          }
        }
      }
    } catch (err) {
      if (err.name === "AbortError") {
        setLiveStatus("");
        setLiveTools([]);
        setOrbState("idle");
        return;
      }
      setBackendOnline(false);
      setLiveStatus("");
      setLiveTools([]);
      const offlineMsg = "SI backend server is offline. Run `start_si.bat` or `server.py` on port 8000.";
      setApiErrorMessage(offlineMsg);
      setConversation((prev) => [
        ...prev,
        { sender: "system-error", text: offlineMsg, time: formatTime() },
      ]);
      setOrbState("idle");
    }
  };

  useEffect(() => {
    handleSubmitRef.current = handleSubmit;
  });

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
        setShowCommandCenter(true);
        setConversation((prev) => [
          ...prev,
          {
            sender: "si",
            text: `Queued background job \`${data.job.id}\`: **${query}**. Monitor progress in Operator Hub → Jobs.`,
            model: "task-runner",
            actions: [],
            time: formatTime(),
          },
        ]);
      }
    } catch {
      setApiErrorMessage("Failed to queue background job.");
    }
  };

  const handleEmergencyStop = async () => {
    stopSpeech();
    if (wavRecorderRef.current) {
      wavRecorderRef.current.stop();
      wavRecorderRef.current = null;
    }
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    if (recognitionRef.current && isVoiceActive) {
      submitOnVoiceEndRef.current = false;
      recognitionRef.current.stop();
    }
    setOrbState("idle");
    setLiveStatus("");
    setLiveTools([]);
    try {
      await fetch(`${API_BASE}/api/stop`, { method: "POST" });
      await syncDashboardData();
    } catch {
      /* ignore */
    }
  };

  const handleTogglePcControl = async () => {
    const next = !pcControlArmed;
    try {
      const res = await fetch(`${API_BASE}/api/control/arm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ armed: next }),
      });
      if (res.ok) setPcControlArmed(next);
    } catch {
      /* ignore */
    }
  };

  const handleDecision = async (approvalId, approve) => {
    try {
      const res = await fetch(`${API_BASE}/api/approvals/${approvalId}/decide`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approve }),
      });
      if (res.ok) {
        const data = await res.json();
        applySnapshot(data);
        const msg = approve
          ? `Approved and executed \`${data.approval?.tool_name}\`: ${
              data.result?.ok ? "Completed successfully." : data.result?.error || "Finished."
            }`
          : `Denied action \`${data.approval?.tool_name}\`.`;
        setConversation((prev) => [
          ...prev,
          { sender: "si", text: msg, model: "safety-gate", actions: [], time: formatTime() },
        ]);
        fetch(`${API_BASE}/api/files`).then((r) => (r.ok ? r.json() : null)).then((f) => f && setFiles(f));
      }
    } catch {
      setApiErrorMessage("Failed to submit approval decision.");
    }
  };

  const handleOrbClick = () => {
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
    } else {
      const states = ["idle", "listening", "thinking", "speaking"];
      const nextState = states[(states.indexOf(orbState) + 1) % states.length];
      setOrbState(nextState);
      setAudioLevel(nextState === "speaking" ? 0.65 : 0);
    }
  };

  const cycleVoiceMode = () => {
    const order = ["manual", "handsfree", "wakeword"];
    const next = order[(order.indexOf(voiceMode) + 1) % order.length];
    setVoiceMode(next);
    if (next === "wakeword" && (whisperReadyRef.current || recognitionRef.current) && !isVoiceActive) {
      startVoiceCapture();
    }
  };

  const handleClearHistory = async () => {
    try {
      await fetch(`${API_BASE}/api/history/clear`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: "default" }),
      });
    } catch {
      /* ignore */
    }
    setConversation([
      {
        sender: "si",
        text: "Short-term session buffer cleared. Long-term memories remain intact.",
        model: activeModel,
        actions: [],
        time: formatTime(),
      },
    ]);
  };

  const latestSiMessage = [...conversation].reverse().find((m) => m.sender === "si");
  const pendingCount = tasks.filter((t) => t.status !== "done").length;

  return (
    <div className="si-app" data-theme={theme}>
      <SIAnimatedAIWallpaper className="si-background-wallpaper" />

      {/* Top HUD Bar */}
      <header className="si-hud-header">
        <div className="si-brand">
          <span className={`si-status-dot ${backendOnline ? "online" : "offline"}`} />
          <div className="si-brand-text">
            <span className="si-title">SI · HYBRID OPERATOR</span>
            <span className="si-meta">
              {backendOnline
                ? `${operationMode.toUpperCase()} · ${activeProvider.toUpperCase()}:${activeModel.toUpperCase()} · ${
                    connectivity?.internet_online ? "NET ON" : "OFFLINE"
                  }${connectivity?.ollama_online ? " · OLLAMA OK" : ""}${
                    telemetry ? ` · CPU ${telemetry.cpu_percent}%` : ""
                  }${connectivity?.gpu ? ` · GPU ${connectivity.gpu.util_percent}%` : ""}`
                : "SERVER OFFLINE (PORT 8000)"}
            </span>
          </div>
        </div>

        <div className="si-hud-actions">
          <button
            type="button"
            className={`si-hud-btn ${showCommandCenter ? "active" : ""}`}
            onClick={() => setShowCommandCenter(!showCommandCenter)}
            title="Jobs, Tasks, Memory, Files & System"
          >
            ⚡ HUB {pendingCount > 0 ? `(${pendingCount})` : ""}
          </button>

          <button
            type="button"
            className={`si-hud-btn ${pcControlArmed ? "active" : ""}`}
            onClick={handleTogglePcControl}
            title="Toggle Windows PC Control (Armed vs Read-Only Safe Mode)"
          >
            {pcControlArmed ? "🛡 PC ARMED" : "🔒 SAFE MODE"}
          </button>

          <button
            type="button"
            className="si-hud-btn si-stop-btn"
            onClick={handleEmergencyStop}
            title="Emergency STOP: halt running commands, subprocesses, and voice"
          >
            ■ STOP
          </button>

          {voiceSupported && (
            <button
              type="button"
              className={`si-hud-btn ${voiceMode !== "manual" ? "active" : ""}`}
              onClick={cycleVoiceMode}
              title="Cycle Voice Mode: Manual → Hands-Free → Wake-Word ('Hey SI')"
            >
              {voiceMode === "manual" && "🎙 MANUAL"}
              {voiceMode === "handsfree" && "🎙 HANDS-FREE"}
              {voiceMode === "wakeword" && "🎙 HEY SI"}
            </button>
          )}

          <button
            type="button"
            className={`si-hud-btn ${ttsEnabled ? "active" : ""}`}
            onClick={() => {
              if (ttsEnabled) stopSpeech();
              setTtsEnabled(!ttsEnabled);
            }}
            title="Toggle Voice Output / Silent Text Mode"
          >
            {ttsEnabled ? "🔊" : "🔇"}
          </button>

          <button
            type="button"
            className="si-hud-btn"
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            title="Toggle Dark / Light Theme"
          >
            {theme === "dark" ? "☀" : "☾"}
          </button>

          <button
            type="button"
            className={`si-hud-btn ${hasServerKey ? "active" : ""}`}
            onClick={() => setShowSettings(!showSettings)}
            title="API Key, Model Router & Ollama Settings"
          >
            ⚙
          </button>

          <button
            type="button"
            className={`si-hud-btn ${showHistory ? "active" : ""}`}
            onClick={() => setShowHistory(!showHistory)}
            title="Conversation & Execution Logs"
          >
            📑
          </button>
        </div>
      </header>

      {/* Center Stage */}
      <main className="si-main-stage">
        <div className="si-center-content">
          <div className="si-greeting-card">
            <div className="si-greeting-tag">
              <span className="pulse-indicator" />
              {backendOnline
                ? `OPERATOR ONLINE · ${toolCount} TOOLS · ${pcControlArmed ? "PC CONTROL ARMED" : "SAFE MODE"}`
                : "BACKEND OFFLINE · RUN START_SI.BAT"}
            </div>
            <h1 className="si-greeting-title">What shall we execute, Operator?</h1>

            {/* Pending Safety Approval Cards */}
            {approvals.length > 0 && (
              <div className="si-approvals-stack">
                {approvals.map((app) => (
                  <div key={app.id} className="si-approval-card" role="alert">
                    <div className="si-approval-header">
                      <span>⚠ CONFIRMATION REQUIRED · {app.tool_name}</span>
                      <span className="si-task-meta">{app.risk_level.toUpperCase()} RISK</span>
                    </div>
                    <p className="si-approval-reason">{app.reason}</p>
                    <div className="si-approval-actions">
                      <button
                        type="button"
                        className="si-mini-btn active"
                        onClick={() => handleDecision(app.id, true)}
                      >
                        ✓ APPROVE &amp; EXECUTE
                      </button>
                      <button
                        type="button"
                        className="si-mini-btn"
                        onClick={() => handleDecision(app.id, false)}
                      >
                        ✕ DENY
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Live Streaming Execution Status & Token Stream */}
            {orbState === "thinking" && (
              <div className="si-live-exec-card">
                <div className="si-thinking-bubble">
                  <span className="pulse-dot" />
                  <span className="pulse-dot" />
                  <span className="pulse-dot" />
                  <span>{liveStatus || "Executing..."}</span>
                </div>
                {streamingText && (
                  <div className="si-reply-scroll" style={{ marginTop: "8px", textAlign: "left" }}>
                    <MarkdownView text={streamingText} />
                  </div>
                )}
                {liveTools.length > 0 && (
                  <div className="si-actions-strip" style={{ marginTop: "6px", borderTop: 0, paddingTop: 0 }}>
                    {liveTools.map((lt, idx) => (
                      <span key={idx} className={`si-action-pill ${lt.status === "err" ? "err" : ""}`}>
                        {lt.status === "running" ? "⏳" : lt.status === "ok" ? "✓" : "✕"} {lt.tool}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}

            {apiErrorMessage && (
              <div className="si-error-banner" role="alert">
                <span className="si-error-badge">⚠ SYSTEM ALERT</span>
                <p>{apiErrorMessage}</p>
              </div>
            )}

            {!apiErrorMessage && orbState !== "thinking" && latestSiMessage && (
              <div className="si-live-reply-banner">
                <div className="si-reply-header-row">
                  <span className="si-reply-label">
                    SI · {(latestSiMessage.model || "CORE").toUpperCase()}
                    {latestSiMessage.route_tier ? ` · ${latestSiMessage.route_tier.toUpperCase()}` : ""}
                    {latestSiMessage.response_language ? ` · ${latestSiMessage.response_language.toUpperCase()}` : ""}
                    {latestSiMessage.duration_ms ? ` · ${latestSiMessage.duration_ms}ms` : ""}
                  </span>
                  <div className="si-reply-mini-actions">
                    {orbState === "speaking" ? (
                      <button type="button" className="si-mini-pill-btn" onClick={stopSpeech}>
                        ■ STOP VOICE
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="si-mini-pill-btn"
                        onClick={() => speakResponse(latestSiMessage.text)}
                      >
                        ▶ SPEAK
                      </button>
                    )}
                  </div>
                </div>

                <div className="si-reply-scroll">
                  <MarkdownView text={latestSiMessage.text} />
                </div>

                {/* Inline Screenshots & Downloadable Files from executed tools */}
                {Array.isArray(latestSiMessage.actions) &&
                  latestSiMessage.actions.some((a) => a.screenshot_url || a.download_url) && (
                    <div className="si-artifacts-strip">
                      {latestSiMessage.actions.map((act, i) => (
                        <div key={i} className="si-artifact-item">
                          {act.screenshot_url && (
                            <a href={`${API_BASE}${act.screenshot_url}`} target="_blank" rel="noopener noreferrer">
                              <img
                                src={`${API_BASE}${act.screenshot_url}`}
                                alt="Captured screen"
                                className="si-shot-thumb"
                              />
                            </a>
                          )}
                          {act.download_url && (
                            <a
                              href={`${API_BASE}${act.download_url}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="si-mini-pill-btn"
                            >
                              📄 OPEN GENERATED FILE
                            </a>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                {Array.isArray(latestSiMessage.actions) && latestSiMessage.actions.length > 0 && (
                  <div className="si-actions-strip">
                    <span className="si-actions-title">EXECUTED:</span>
                    {latestSiMessage.actions.map((act, i) => (
                      <button
                        key={i}
                        type="button"
                        className={`si-action-pill ${act.ok ? "ok" : "err"}`}
                        onClick={() => setExpandedActionsKey(expandedActionsKey === i ? null : i)}
                        title={act.summary}
                      >
                        {act.ok ? "✓" : "✕"} {act.tool}
                      </button>
                    ))}
                    {expandedActionsKey !== null && latestSiMessage.actions[expandedActionsKey] && (
                      <div className="si-action-detail">
                        {latestSiMessage.actions[expandedActionsKey].summary}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Proactive Insights Strip */}
          {insights.length > 0 && (
            <div className="si-insights-row">
              {insights.slice(0, 2).map((ins, i) => (
                <button
                  key={i}
                  type="button"
                  className="si-insight-pill"
                  onClick={() => ins.suggested_prompt && handleSubmit(ins.suggested_prompt)}
                  title={ins.detail}
                >
                  <span>✦ {ins.title}</span>
                </button>
              ))}
            </div>
          )}

          {/* Quick Automation Chips */}
          <div className="si-chips-container">
            {QUICK_PROMPTS.map((prompt, idx) => (
              <button
                key={idx}
                type="button"
                className="si-chip"
                disabled={orbState === "thinking"}
                onClick={() => handleSubmit(prompt)}
              >
                {prompt}
              </button>
            ))}
          </div>

          {/* Command Input Bar */}
          <div className="si-command-bar">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSubmit();
              }}
              className="si-input-form"
            >
              <button
                type="button"
                className={`si-mic-btn ${isVoiceActive ? "listening" : ""}`}
                onClick={handleOrbClick}
                title={voiceSupported ? "Speak command" : "Voice not supported"}
              >
                <svg viewBox="0 0 24 24" fill="currentColor" width="18" height="18">
                  <path d="M12 14c1.66 0 3-1.34 3-3V5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3z" />
                  <path d="M17 11c0 2.76-2.24 5-5 5s-5-2.24-5-5H5c0 3.53 2.61 6.43 6 6.92V21h2v-3.08c3.39-.49 6-3.39 6-6.92h-2z" />
                </svg>
              </button>

              <input
                ref={inputRef}
                type="text"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder="Tell SI what to do (Ctrl+K) — 'Open VS Code', 'Organize Downloads', 'Build PDF report'..."
                className="si-input-field"
                disabled={orbState === "thinking"}
              />

              <button
                type="button"
                className="si-bg-btn"
                disabled={!inputText.trim()}
                onClick={handleRunInBackground}
                title="Queue as concurrent background job"
              >
                🕒 BG
              </button>

              <button
                type="submit"
                className="si-send-btn"
                disabled={!inputText.trim() || orbState === "thinking"}
              >
                {orbState === "thinking" ? "RUNNING..." : "EXECUTE ➔"}
              </button>
            </form>
          </div>
        </div>
      </main>

      {/* Operator Hub Drawer */}
      <CommandCenterDrawer
        open={showCommandCenter}
        onClose={() => setShowCommandCenter(false)}
        tasks={tasks}
        notes={notes}
        routines={routines}
        memories={memories}
        jobs={jobs}
        files={files}
        telemetry={telemetry}
        ollama={connectivity ? { online: connectivity.ollama_online, models: (connectivity.installed_models || []).map((m) => m.name) } : null}
        gpu={connectivity?.gpu || null}
        cacheStats={cacheStats}
        activity={activity}
        apiBase={API_BASE}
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

      {/* Side-Docked SI Orb */}
      <aside className={`si-orb-side-dock ${showHistory ? "shifted" : ""}`} aria-label="SI Animated AI Orb">
        <SIOrb state={orbState} audioLevel={audioLevel} onActivate={handleOrbClick} showLabel={true} />
        <span className="si-side-orb-hint">
          {orbState === "idle" && (voiceMode === "wakeword" ? "SAY 'HEY SI'" : "CLICK TO SPEAK")}
          {orbState === "listening" && "LISTENING..."}
          {orbState === "thinking" && "EXECUTING..."}
          {orbState === "speaking" && "SPEAKING (CLICK TO STOP)"}
        </span>
      </aside>

      {/* Right Slide-Over Logs Drawer */}
      {showHistory && (
        <aside className="si-transcript-drawer">
          <div className="si-transcript-header">
            <h3>EXECUTION LOGS</h3>
            <div className="si-header-btn-group">
              <button type="button" className="si-mini-btn" onClick={handleClearHistory}>
                CLEAR
              </button>
              <button type="button" className="si-close-btn" onClick={() => setShowHistory(false)}>
                ✕
              </button>
            </div>
          </div>

          <div className="si-messages-list">
            {conversation.map((msg, index) => (
              <div key={index} className={`si-message-row ${msg.sender}`}>
                <div className="si-message-header">
                  <span className="si-message-sender">
                    {msg.sender === "si"
                      ? `SI // ${(msg.model || "CORE").toUpperCase()}`
                      : msg.sender === "user"
                      ? "OPERATOR"
                      : "SYSTEM ALERT"}
                  </span>
                  <span className="si-message-time">{msg.time}</span>
                </div>
                <div className="si-message-bubble">
                  {msg.sender === "si" ? <MarkdownView text={msg.text} /> : msg.text}
                </div>
                {Array.isArray(msg.actions) && msg.actions.length > 0 && (
                  <div className="si-msg-actions-meta">Tools: {msg.actions.map((a) => a.tool).join(", ")}</div>
                )}
              </div>
            ))}
            <div ref={messagesEndRef} />
          </div>
        </aside>
      )}

      {/* Settings Modal */}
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
