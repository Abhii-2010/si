import { useState } from "react";

export default function CommandCenterDrawer({
  open,
  onClose,
  tasks = [],
  notes = [],
  routines = [],
  memories = [],
  brainData = { stats: {}, skills: [], lessons: [] },
  onTrainBrain,
  onDeleteBrainSkill,
  jobs = [],
  plans = [],
  files = { outputs: [], screenshots: [] },
  telemetry = null,
  intelTelemetry = null,
  privacyPolicy = "strict",
  ollama = null,
  gpu = null,
  cacheStats = null,
  activity = [],
  onAddTask,
  onToggleTask,
  onDeleteTask,
  onDeleteNote,
  onRunRoutine,
  onCreateRoutine,
  onAddMemory,
  onDeleteMemory,
  onCancelJob,
  onRetryJob,
  onPausePlan,
  onResumePlan,
  onCancelPlan,
  onLaptopCommand,
  isBusy,
  apiBase = "",
}) {
  const [tab, setTab] = useState("jobs");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskPriority, setTaskPriority] = useState("normal");
  const [taskDue, setTaskDue] = useState("");

  const [memContent, setMemContent] = useState("");
  const [memCategory, setMemCategory] = useState("preference");
  const [memImportance, setMemImportance] = useState(4);
  const [memFilter, setMemFilter] = useState("");

  const [routineName, setRoutineName] = useState("");
  const [routineDesc, setRoutineDesc] = useState("");
  const [routinePrompt, setRoutinePrompt] = useState("");
  const [showRoutineForm, setShowRoutineForm] = useState(false);

  if (!open) return null;

  const pendingTasks = tasks.filter((t) => t.status !== "done");
  const doneTasks = tasks.filter((t) => t.status === "done");
  const activeJobsCount = jobs.filter((j) => j.status === "running" || j.status === "queued").length;

  const filteredMemories = memories.filter(
    (m) =>
      !memFilter.trim() ||
      m.content.toLowerCase().includes(memFilter.toLowerCase()) ||
      m.category.toLowerCase().includes(memFilter.toLowerCase())
  );

  const handleTaskSubmit = async (e) => {
    e.preventDefault();
    if (!taskTitle.trim()) return;
    await onAddTask({ title: taskTitle.trim(), priority: taskPriority, due_at: taskDue.trim() });
    setTaskTitle("");
    setTaskDue("");
    setTaskPriority("normal");
  };

  const handleMemorySubmit = async (e) => {
    e.preventDefault();
    if (!memContent.trim()) return;
    await onAddMemory({ content: memContent.trim(), category: memCategory, importance: Number(memImportance) });
    setMemContent("");
  };

  const handleRoutineSubmit = async (e) => {
    e.preventDefault();
    if (!routineName.trim() || !routinePrompt.trim()) return;
    await onCreateRoutine({
      name: routineName.trim(),
      description: routineDesc.trim(),
      prompt: routinePrompt.trim(),
    });
    setRoutineName("");
    setRoutineDesc("");
    setRoutinePrompt("");
    setShowRoutineForm(false);
  };

  return (
    <aside className="si-command-drawer" aria-label="SI Operator Hub">
      <div className="si-transcript-header">
        <h3>OPERATOR HUB</h3>
        <button type="button" className="si-close-btn" onClick={onClose} title="Close Operator Hub">
          ✕
        </button>
      </div>

      <div className="si-drawer-tabs five-tabs">
        <button type="button" className={`si-drawer-tab ${tab === "jobs" ? "active" : ""}`} onClick={() => setTab("jobs")}>
          JOBS {activeJobsCount > 0 ? `(${activeJobsCount})` : ""}
        </button>
        <button type="button" className={`si-drawer-tab ${tab === "tasks" ? "active" : ""}`} onClick={() => setTab("tasks")}>
          TASKS ({pendingTasks.length})
        </button>
        <button type="button" className={`si-drawer-tab ${tab === "memory" ? "active" : ""}`} onClick={() => setTab("memory")}>
          BRAIN ({(brainData?.stats?.skills_count || 0) + memories.length})
        </button>
        <button type="button" className={`si-drawer-tab ${tab === "routines" ? "active" : ""}`} onClick={() => setTab("routines")}>
          FILES &amp; AUTO
        </button>
        <button type="button" className={`si-drawer-tab ${tab === "system" ? "active" : ""}`} onClick={() => setTab("system")}>
          SYSTEM
        </button>
      </div>

      <div className="si-drawer-body">
        {tab === "jobs" && (
          <div className="si-tab-section">
            {plans.length > 0 && (
              <>
                <div className="si-section-divider" style={{ marginTop: 0 }}>EXECUTION PLANS ({plans.length})</div>
                <div className="si-item-list">
                  {plans.map((p) => {
                    const planObj = p.plan || p;
                    const pid = p.plan_id || planObj.plan_id || p.id;
                    const pstatus = p.status || planObj.status || "queued";
                    const steps = Array.isArray(planObj.steps) ? planObj.steps : [];
                    return (
                      <div key={pid} className={`si-job-card si-plan-card status-${pstatus}`}>
                        <div className="si-routine-top">
                          <span className={`si-job-badge status-${pstatus}`}>
                            {pstatus.toUpperCase()}
                          </span>
                          <span className="si-task-meta">
                            {(p.intent || planObj.intent) ? `${String(p.intent || planObj.intent).toUpperCase()} · ` : ""}
                            {planObj.privacy_level ? `${String(planObj.privacy_level).toUpperCase()} · ` : ""}
                            {steps.length} step{steps.length === 1 ? "" : "s"}
                          </span>
                        </div>
                        <div className="si-task-title" style={{ marginTop: "4px" }}>{p.goal || planObj.goal}</div>
                        {p.routing_explanation && (
                          <div className="si-task-meta" style={{ marginTop: "3px" }}>{p.routing_explanation}</div>
                        )}
                        {steps.length > 0 && (
                          <div className="si-plan-steps">
                            {steps.map((st) => (
                              <div key={st.id} className={`si-plan-step-row state-${st.state || "pending"}`}>
                                <span className={`si-step-badge state-${st.state || "pending"}`}>
                                  {(st.state || "pending").toUpperCase()}
                                </span>
                                <div className="si-plan-step-text">
                                  <div>{st.description}</div>
                                  {(st.verification_result?.evidence || st.verification_result?.summary) && (
                                    <div className="si-step-verify">
                                      {st.verification_result.verified ? "✓ Verified:" : "⚠ Check:"}{" "}
                                      {st.verification_result.evidence || st.verification_result.summary}
                                    </div>
                                  )}
                                  {st.error && <div className="si-job-error">{st.error}</div>}
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                        {(pstatus === "running" || pstatus === "queued" || pstatus === "paused" || pstatus === "planned") && (
                          <div className="si-job-actions">
                            {(pstatus === "running" || pstatus === "queued") && (
                              <button type="button" className="si-mini-btn" onClick={() => onPausePlan?.(pid)}>
                                ⏸ PAUSE
                              </button>
                            )}
                            {pstatus === "paused" && (
                              <button type="button" className="si-mini-btn active" onClick={() => onResumePlan?.(pid)}>
                                ▶ RESUME
                              </button>
                            )}
                            <button type="button" className="si-mini-btn" onClick={() => onCancelPlan?.(pid)}>
                              ■ CANCEL PLAN
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
                <div className="si-section-divider">BACKGROUND JOBS ({jobs.length})</div>
              </>
            )}

            {jobs.length === 0 && plans.length === 0 ? (
              <p className="si-empty-hint">No execution jobs recorded yet. Send a command or run a background job.</p>
            ) : (
              <div className="si-item-list">
                {jobs.map((j) => (
                  <div key={j.id} className={`si-job-card status-${j.status}`}>
                    <div className="si-routine-top">
                      <span className={`si-job-badge status-${j.status}`}>{j.status.toUpperCase()}</span>
                      <span className="si-task-meta">
                        {j.route_tier ? `${j.route_tier.toUpperCase()} · ` : ""}
                        {j.created_at?.split("T")[1] || j.status}
                      </span>
                    </div>
                    <div className="si-task-title" style={{ marginTop: "4px" }}>{j.title}</div>
                    {Array.isArray(j.tools) && j.tools.length > 0 && (
                      <div className="si-task-meta" style={{ marginTop: "4px" }}>
                        Tools: {j.tools.join(", ")}
                      </div>
                    )}
                    {j.error_text && <div className="si-job-error">{j.error_text}</div>}
                    <div className="si-job-actions">
                      {(j.status === "running" || j.status === "queued") && (
                        <button type="button" className="si-mini-btn" onClick={() => onCancelJob(j.id)}>
                          ■ CANCEL
                        </button>
                      )}
                      {(j.status === "failed" || j.status === "cancelled" || j.status === "completed") && (
                        <button type="button" className="si-mini-btn active" onClick={() => onRetryJob(j.id)}>
                          ↻ RETRY
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {tab === "tasks" && (
          <div className="si-tab-section">
            <form onSubmit={handleTaskSubmit} className="si-inline-form">
              <input
                type="text"
                value={taskTitle}
                onChange={(e) => setTaskTitle(e.target.value)}
                placeholder="Add new task or reminder..."
                className="si-drawer-input"
              />
              <div className="si-inline-row">
                <select value={taskPriority} onChange={(e) => setTaskPriority(e.target.value)} className="si-drawer-select">
                  <option value="high">High</option>
                  <option value="normal">Normal</option>
                  <option value="low">Low</option>
                </select>
                <input
                  type="text"
                  value={taskDue}
                  onChange={(e) => setTaskDue(e.target.value)}
                  placeholder="Due (optional)"
                  className="si-drawer-input small"
                />
                <button type="submit" className="si-mini-btn active">+ ADD</button>
              </div>
            </form>

            {pendingTasks.length === 0 && doneTasks.length === 0 && (
              <p className="si-empty-hint">No tasks queued. Tell SI to plan your day or add one above.</p>
            )}

            <div className="si-item-list">
              {pendingTasks.map((t) => (
                <div key={t.id} className={`si-task-card priority-${t.priority}`}>
                  <button type="button" className="si-task-check" onClick={() => onToggleTask(t.id, "done")} title="Mark complete">○</button>
                  <div className="si-task-info">
                    <span className="si-task-title">{t.title}</span>
                    <span className="si-task-meta">#{t.id} · {t.priority.toUpperCase()}{t.due_at ? ` · DUE: ${t.due_at}` : ""}</span>
                  </div>
                  <button type="button" className="si-del-btn" onClick={() => onDeleteTask(t.id)}>✕</button>
                </div>
              ))}

              {doneTasks.length > 0 && (
                <>
                  <div className="si-section-divider">COMPLETED ({doneTasks.length})</div>
                  {doneTasks.map((t) => (
                    <div key={t.id} className="si-task-card done">
                      <button type="button" className="si-task-check checked" onClick={() => onToggleTask(t.id, "pending")}>✓</button>
                      <div className="si-task-info">
                        <span className="si-task-title">{t.title}</span>
                        <span className="si-task-meta">#{t.id} · DONE</span>
                      </div>
                      <button type="button" className="si-del-btn" onClick={() => onDeleteTask(t.id)}>✕</button>
                    </div>
                  ))}
                </>
              )}
            </div>
          </div>
        )}

        {tab === "memory" && (
          <div className="si-tab-section">
            <div className="si-note-card" style={{ marginBottom: "10px", borderColor: "rgba(158, 196, 184, 0.35)" }}>
              <div className="si-routine-top">
                <strong style={{ fontSize: "11px", letterSpacing: "0.06em" }}>
                  ADAPTIVE SELF-TRAINING BRAIN · {(brainData?.stats?.time_bucket || "ready").toUpperCase()}
                </strong>
                <button
                  type="button"
                  className="si-mini-btn active"
                  onClick={onTrainBrain}
                >
                  ⚡ TRAIN NOW
                </button>
              </div>
              <div className="si-task-meta" style={{ marginTop: "6px" }}>
                Skills: {brainData?.stats?.skills_count ?? 0} · Error Fixes: {brainData?.stats?.lessons_count ?? 0} · Success: {brainData?.stats?.success_rate ?? 100}% · Confidence: {brainData?.stats?.avg_confidence ?? 0}%
              </div>
              {Array.isArray(brainData?.skills) && brainData.skills.length > 0 && (
                <div className="si-item-list" style={{ marginTop: "8px", maxHeight: "150px", overflowY: "auto" }}>
                  {brainData.skills.slice(0, 6).map((sk) => (
                    <div key={sk.id} className="si-note-card" style={{ padding: "6px 8px" }}>
                      <div className="si-routine-top">
                        <span className="si-act-badge ok">
                          ★{Math.round((sk.confidence || 0) * 100)}% · {(sk.time_bucket || "all").toUpperCase()} · {sk.success_count}×
                        </span>
                        {onDeleteBrainSkill && (
                          <button type="button" className="si-del-btn" onClick={() => onDeleteBrainSkill(sk.id)}>✕</button>
                        )}
                      </div>
                      <div style={{ fontSize: "11.5px", marginTop: "3px" }}>{sk.task_example}</div>
                      <div className="si-task-meta" style={{ marginTop: "2px", wordBreak: "break-word" }}>{sk.solution_recipe}</div>
                    </div>
                  ))}
                </div>
              )}
              {Array.isArray(brainData?.lessons) && brainData.lessons.length > 0 && (
                <div className="si-task-meta" style={{ marginTop: "6px" }}>
                  Latest error lesson: {brainData.lessons[0].fix_recipe}
                </div>
              )}
            </div>

            <form onSubmit={handleMemorySubmit} className="si-inline-form">
              <input
                type="text"
                value={memContent}
                onChange={(e) => setMemContent(e.target.value)}
                placeholder="Teach SI a preference, folder path, or workflow..."
                className="si-drawer-input"
              />
              <div className="si-inline-row">
                <select value={memCategory} onChange={(e) => setMemCategory(e.target.value)} className="si-drawer-select">
                  <option value="preference">Preference</option>
                  <option value="project">Project</option>
                  <option value="environment">Environment</option>
                  <option value="workflow">Workflow</option>
                  <option value="error_fix">Error Fix</option>
                  <option value="fact">Fact</option>
                </select>
                <select value={memImportance} onChange={(e) => setMemImportance(e.target.value)} className="si-drawer-select">
                  <option value={5}>Imp: 5</option>
                  <option value={4}>Imp: 4</option>
                  <option value={3}>Imp: 3</option>
                  <option value={2}>Imp: 2</option>
                </select>
                <button type="submit" className="si-mini-btn active">+ SAVE</button>
              </div>
            </form>

            <input
              type="text"
              value={memFilter}
              onChange={(e) => setMemFilter(e.target.value)}
              placeholder="Filter stored memories..."
              className="si-drawer-input"
            />

            <div className="si-item-list">
              {filteredMemories.length === 0 ? (
                <p className="si-empty-hint">No long-term memories stored yet.</p>
              ) : (
                filteredMemories.map((m) => (
                  <div key={m.id} className="si-note-card">
                    <div className="si-routine-top">
                      <span className="si-act-badge ok">[{m.category.toUpperCase()}] ★{m.importance}</span>
                      <button type="button" className="si-del-btn" onClick={() => onDeleteMemory(m.id)}>✕</button>
                    </div>
                    <p className="si-note-content">{m.content}</p>
                    <span className="si-task-meta">USED {m.access_count}x · {m.last_used_at?.replace("T", " ")}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {tab === "routines" && (
          <div className="si-tab-section">
            <div className="si-section-actions">
              <button type="button" className="si-mini-btn active" onClick={() => setShowRoutineForm(!showRoutineForm)}>
                {showRoutineForm ? "CANCEL" : "+ NEW ROUTINE"}
              </button>
            </div>

            {showRoutineForm && (
              <form onSubmit={handleRoutineSubmit} className="si-inline-form">
                <input type="text" value={routineName} onChange={(e) => setRoutineName(e.target.value)} placeholder="Routine name" className="si-drawer-input" />
                <input type="text" value={routineDesc} onChange={(e) => setRoutineDesc(e.target.value)} placeholder="Short description" className="si-drawer-input" />
                <textarea rows={3} value={routinePrompt} onChange={(e) => setRoutinePrompt(e.target.value)} placeholder="Command prompt..." className="si-drawer-textarea" />
                <button type="submit" className="si-mini-btn active">SAVE ROUTINE</button>
              </form>
            )}

            <div className="si-section-divider">AUTOMATION ROUTINES</div>
            <div className="si-item-list">
              {routines.map((r) => (
                <div key={r.id} className="si-routine-card">
                  <div className="si-routine-top">
                    <strong>{r.name}</strong>
                    <button type="button" className="si-mini-btn active" disabled={isBusy} onClick={() => onRunRoutine(r)}>▶ RUN</button>
                  </div>
                  {r.description && <p className="si-routine-desc">{r.description}</p>}
                </div>
              ))}
            </div>

            <div className="si-section-divider">GENERATED PDFs &amp; OUTPUTS ({files.outputs?.length || 0})</div>
            <div className="si-item-list">
              {(files.outputs || []).map((f) => (
                <a key={f.name} href={`${apiBase}${f.url}`} target="_blank" rel="noopener noreferrer" className="si-file-link-card">
                  <span>📄 {f.name}</span>
                  <span className="si-task-meta">{Math.max(1, Math.round(f.bytes / 1024))} KB</span>
                </a>
              ))}
            </div>

            <div className="si-section-divider">NOTES ({notes.length})</div>
            <div className="si-item-list">
              {notes.map((n) => (
                <div key={n.id} className="si-note-card">
                  <div className="si-routine-top">
                    <strong>{n.title}</strong>
                    <button type="button" className="si-del-btn" onClick={() => onDeleteNote(n.id)}>✕</button>
                  </div>
                  <p className="si-note-content">{n.content}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === "system" && (
          <div className="si-tab-section">
            <div className="si-section-divider" style={{ marginTop: 0 }}>SINGLE-COMMAND LAPTOP CONTROL</div>
            <div className="si-laptop-grid">
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ mode: "focus" })}>🎯 Focus Mode</button>
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ mode: "night" })}>🌙 Night Mode</button>
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ mode: "presentation" })}>📽 Present</button>
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ mode: "clean" })}>🧹 Clean PC</button>
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ action: "volume_down" })}>🔉 Vol -</button>
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ action: "volume_up" })}>🔊 Vol +</button>
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ action: "brightness_down" })}>🔅 Dim</button>
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ action: "brightness_up" })}>🔆 Bright</button>
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ action: "media_play_pause" })}>⏯ Media</button>
              <button type="button" className="si-mini-btn" onClick={() => onLaptopCommand?.({ action: "lock_screen" })}>🔒 Lock PC</button>
            </div>
            {telemetry ? (
              <div className="si-telemetry-panel">
                <div className="si-telemetry-row">
                  <span>HOST</span>
                  <strong>{telemetry.machine} ({telemetry.os})</strong>
                </div>
                <div className="si-meter">
                  <div className="si-meter-label"><span>CPU ({telemetry.cpu_cores} CORES)</span><span>{telemetry.cpu_percent}%</span></div>
                  <div className="si-meter-track"><div className="si-meter-fill" style={{ width: `${telemetry.cpu_percent}%` }} /></div>
                </div>
                <div className="si-meter">
                  <div className="si-meter-label"><span>RAM ({telemetry.memory_used_gb}/{telemetry.memory_total_gb} GB)</span><span>{telemetry.memory_percent}%</span></div>
                  <div className="si-meter-track"><div className="si-meter-fill" style={{ width: `${telemetry.memory_percent}%` }} /></div>
                </div>
                <div className="si-meter">
                  <div className="si-meter-label"><span>DISK ({telemetry.disk_free_gb} GB FREE)</span><span>{telemetry.disk_percent}%</span></div>
                  <div className="si-meter-track"><div className="si-meter-fill" style={{ width: `${telemetry.disk_percent}%` }} /></div>
                </div>
                <div className="si-telemetry-row"><span>UPTIME</span><strong>{telemetry.uptime}</strong></div>
                {gpu && (
                  <div className="si-meter">
                    <div className="si-meter-label"><span>GPU ({gpu.name})</span><span>{gpu.util_percent}% · {gpu.vram_used_mb}/{gpu.vram_total_mb} MB</span></div>
                    <div className="si-meter-track"><div className="si-meter-fill" style={{ width: `${gpu.vram_percent}%` }} /></div>
                  </div>
                )}
                {telemetry.battery && (
                  <div className="si-telemetry-row"><span>POWER</span><strong>{telemetry.battery.percent}% ({telemetry.battery.plugged_in ? "Charging" : "Battery"})</strong></div>
                )}
                {ollama && (
                  <div className="si-telemetry-row">
                    <span>OLLAMA LOCAL</span>
                    <strong>{ollama.online ? `ONLINE (${ollama.models?.length || 0} models)` : "OFFLINE"}</strong>
                  </div>
                )}
                {cacheStats && (
                  <div className="si-telemetry-row">
                    <span>RESPONSE CACHE</span>
                    <strong>{cacheStats.entries} entries ({cacheStats.hits} hits)</strong>
                  </div>
                )}
              </div>
            ) : (
              <p className="si-empty-hint">Telemetry unavailable while backend is offline.</p>
            )}

            <div className="si-section-divider">MODEL INTELLIGENCE TELEMETRY ({privacyPolicy.toUpperCase()})</div>
            {intelTelemetry && (intelTelemetry.total_calls > 0 || (intelTelemetry.models && intelTelemetry.models.length > 0)) ? (
              <div className="si-telemetry-panel">
                <div className="si-telemetry-row">
                  <span>CALLS / FALLBACKS</span>
                  <strong>{intelTelemetry.total_calls} calls · {intelTelemetry.fallback_events || 0} fallbacks</strong>
                </div>
                {(intelTelemetry.total_reported_input_tokens != null || intelTelemetry.total_reported_output_tokens != null) && (
                  <div className="si-telemetry-row">
                    <span>REPORTED TOKENS (IN / OUT)</span>
                    <strong>{intelTelemetry.total_reported_input_tokens ?? 0} / {intelTelemetry.total_reported_output_tokens ?? 0}</strong>
                  </div>
                )}
                {intelTelemetry.resources?.pool_limits && (
                  <div className="si-telemetry-row">
                    <span>CONCURRENCY SLOTS</span>
                    <strong>
                      Ollama≤{intelTelemetry.resources.pool_limits.ollama_max_concurrent} · Gemini≤{intelTelemetry.resources.pool_limits.gemini_max_concurrent} · Workers={intelTelemetry.resources.pool_limits.background_workers}
                    </strong>
                  </div>
                )}
                {Array.isArray(intelTelemetry.models) && intelTelemetry.models.map((m) => (
                  <div key={`${m.provider}:${m.model}`} className="si-telemetry-row">
                    <span>{m.provider}/{m.model}</span>
                    <strong>
                      {m.calls}x · {m.avg_latency_ms}ms
                      {m.avg_ttft_ms != null ? ` (TTFT ${m.avg_ttft_ms}ms)` : ""}
                      {m.estimated_cost_usd != null ? ` · $${Number(m.estimated_cost_usd).toFixed(5)}` : ""}
                    </strong>
                  </div>
                ))}
                {Array.isArray(intelTelemetry.recent) && intelTelemetry.recent.slice(0, 6).map((row) => (
                  <div key={row.id} className="si-activity-row" style={{ marginTop: "4px" }}>
                    <span className={`si-act-badge ${row.success ? "ok" : "err"}`}>
                      {row.provider}/{row.model}
                    </span>
                    <span className="si-act-summary">
                      {row.latency_ms}ms
                      {row.input_tokens != null && row.output_tokens != null ? ` · ${row.input_tokens + row.output_tokens} tok` : ""}
                      {row.fallback_from ? ` · from ${row.fallback_from}` : ""}
                      {row.error_text ? ` · ${row.error_text}` : ""}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="si-empty-hint">
                No model telemetry recorded yet
                {intelTelemetry?.resources?.capacity?.reason ? ` · ${intelTelemetry.resources.capacity.reason}` : "."}
              </p>
            )}

            <div className="si-section-divider">RECENT EXECUTION AUDIT</div>
            <div className="si-item-list">
              {activity.map((item) => (
                <div key={item.id} className="si-activity-row">
                  <span className={`si-act-badge ${item.status === "ok" ? "ok" : "err"}`}>{item.tool_name}</span>
                  <span className="si-act-summary">{item.summary}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
