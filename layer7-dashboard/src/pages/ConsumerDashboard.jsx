import React, { useEffect, useState, useCallback } from "react";
import { Radio, Trash2, PhoneCall, ShieldAlert, Link2, CheckCircle2, Unlink } from "lucide-react";
import MessageReview from "../components/MessageReview.jsx";
import IntelligenceReports from "../components/IntelligenceReports.jsx";
import GlassCard from "../components/GlassCard.jsx";
import StatusPill from "../components/StatusPill.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { interceptionApi, historyApi, engineApi } from "../lib/api";

function ScamMeter({ value = 0 }) {
  const pct = Math.round((value || 0) * 100);
  const tone = pct >= 70 ? "bg-danger" : pct >= 35 ? "bg-warning" : "bg-neon";
  return (
    <div className="h-1.5 w-24 overflow-hidden rounded-full bg-black/40">
      <div className={`h-full ${tone}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export default function ConsumerDashboard() {
  const { user } = useAuth();
  const [stage, setStage] = useState("idle"); // idle | linking | awaiting_code | linked
  const [form, setForm] = useState({ api_id: "", api_hash: "", phone: "" });
  const [code, setCode] = useState("");
  const [linkError, setLinkError] = useState(null);
  const [linkBusy, setLinkBusy] = useState(false);
  const [unlinkBusy, setUnlinkBusy] = useState(false);

  const [reports, showReports] = useState(true);
  const [epoch, reset] = useState(0);
  const [logs, setLogs] = useState([]);
  const [logsError, setLogsError] = useState(null);
  const [logsLoading, setLogsLoading] = useState(true);

  const [wipeConfirm, setWipeConfirm] = useState(false);
  const [wipeBusy, setWipeBusy] = useState(false);
  const [wipeStatus, setWipeStatus] = useState(null);

  const [personas, setPersonas] = useState([]);
  const [selectedPersona, setSelectedPersona] = useState("auto");
  const [phase, setPhase] = useState("checking");
  const engineRunning = phase === "running";
  const canStop = engineRunning || phase === "starting";
  const canStart = phase === "idle" || phase === "failed";
  const stateLabel = {running:"Live", starting:"Starting", stopping:"Stopping", idle:"Idle", failed:"Failed", busy:"In use", checking:"Checking"};
  const [engineBusy, setEngineBusy] = useState(false);
  const [engineError, setEngineError] = useState(null);
  const [engineStatusLoading, setEngineStatusLoading] = useState(false);

  // Check if session is already linked on boot
  useEffect(() => {
    interceptionApi.sessionStatus()
      .then(({ data }) => {
        if (data?.linked) {
          setStage("linked");
          if (data.phone) setForm((f) => ({ ...f, phone: data.phone }));
        }
      })
      .catch(() => {
        // Fallback: remains idle if check fails
      });
  }, []);

  const [query, setQuery] = useState("");
  const [refreshId, refresh] = useState(0);

  useEffect(() => {
    if (reports || wipeBusy) return;
    let cancelled = false;
    let timer;
    async function poll() {
      try {
        const {data} = await historyApi.list(user.username);
        if (cancelled) return;
        const turns = Array.isArray(data) ? data : data.conversations;
        setLogs([...turns].reverse());
        setLogsError(null);
      } catch {
        if (!cancelled) setLogsError("Could not refresh chats. Retrying…");
      } finally {
        if (!cancelled) {
          setLogsLoading(false);
          timer = setTimeout(poll, 5000);
        }
      }
    }
    poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [reports, user.username, wipeBusy, refreshId]);

  const applyStatus = useCallback((data) => {
    setPhase(data.status || (data.running ? "running" : "idle"));
    if (data.persona) setSelectedPersona(data.persona);
  }, []);

  useEffect(() => {
    if (stage !== "linked") return;
    let cancelled = false;
    setEngineStatusLoading(true);
    engineApi.listPersonas().then(({data}) => {
      if (!cancelled) setPersonas(data);
    }).catch(() => {
      if (!cancelled) setEngineError("Cannot load personas. Refresh to retry.");
    }).finally(() => { if (!cancelled) setEngineStatusLoading(false); });
    return () => { cancelled = true; };
  }, [stage]);

  const [offline, setOffline] = useState(false);
  useEffect(() => {
    if (stage !== "linked" || engineBusy || unlinkBusy) return;
    let cancelled = false, timer;
    async function poll(){
      let delay = 3000;
      try {
        const {data} = await engineApi.status();
        if (cancelled) return;
        applyStatus(data);
        setOffline(false);
        if (["starting","stopping"].includes(data.status)) delay = 600;
      } catch {
        if (!cancelled) setOffline(true);
      } finally {
        if (!cancelled) timer = setTimeout(poll, delay);
      }
    }
    poll();
    return () => {cancelled=true; clearTimeout(timer);};
  }, [stage, engineBusy, unlinkBusy, applyStatus]);

  async function handleSetupLink(e) {
    e.preventDefault();
    setLinkError(null);
    setLinkBusy(true);
    try {
      await interceptionApi.setupLink(user.username, form.api_id, form.api_hash, form.phone);
      setStage("awaiting_code");
    } catch (err) {
      setLinkError(err?.response?.data?.detail || "Telethon handshake failed. Verify api_id / api_hash.");
    } finally {
      setLinkBusy(false);
    }
  }

  async function handleVerifyCode(e) {
    e.preventDefault();
    setLinkError(null);
    setLinkBusy(true);
    try {
      await interceptionApi.verifyCode(user.username, code);
      setStage("linked");
    } catch (err) {
      setLinkError(err?.response?.data?.detail || "Verification code rejected.");
    } finally {
      setLinkBusy(false);
    }
  }

  async function handleUnlinkSession() {
    if (!window.confirm("Disconnect Telegram? This deletes the active session file and resets monitoring.")) {
      return;
    }
    setUnlinkBusy(true);
    try {
      await interceptionApi.unlinkSession();
      setStage("idle");
      setCode("");
      setPhase("checking");
      setSelectedPersona("auto");
    } catch (err) {
      alert(err?.response?.data?.detail || "Failed to disconnect Telegram session.");
    } finally {
      setUnlinkBusy(false);
    }
  }

  async function handleWipe() {
    setWipeBusy(true);
    setWipeStatus(null);
    try {
      await historyApi.clear(user.username);
      setWipeStatus({ tone: "ok", message: "Historical data wiped." });
      setLogs([]);
      setQuery("");
      reset(n => n + 1);
    } catch (err) {
      setWipeStatus({
        tone: "error",
        message: err?.response?.data?.detail || "Wipe request failed.",
      });
    } finally {
      setWipeBusy(false);
      setWipeConfirm(false);
    }
  }

  async function controlEngine(action) {
    setEngineBusy(true);
    setEngineError(null);
    try {
      const {data} = await action();
      applyStatus(data);
      setOffline(false);
    } catch (err) {
      setEngineError(err?.response?.data?.detail || "Engine request failed. Check the status before retrying.");
    } finally {
      setEngineBusy(false);
    }
  }

  function choosePersona(id) {
    if (engineRunning) controlEngine(() => engineApi.switchPersona(id));
    else setSelectedPersona(id);
  }

  const search = query.toLowerCase().trim();
  const grouped = logs.reduce((acc, turn) => {
    if (search && ![turn.message, turn.original_text, turn.phone_number, turn.session_id?.slice(-4)]
      .some(value => value?.toLowerCase().includes(search))) return acc;
    const key = turn.session_id || "unassigned";
    (acc[key] ||= []).push(turn);
    return acc;
  }, {});

  return (
    <div className="mx-auto grid max-w-6xl gap-5 px-5 py-6 consumer-grid grid-cols-1 lg:grid-cols-[360px_minmax(0,1fr)]">
      <div className="space-y-5">
        <GlassCard
          eyebrow="Layer 1 :: Ingress"
          title="Telegram Integration"
          actions={
            <StatusPill tone={stage === "linked" ? "active" : "idle"} pulse={stage === "linked"}>
              {stage === "linked" ? "Linked" : "Not linked"}
            </StatusPill>
          }
        >
          {stage !== "linked" ? (
            <form onSubmit={stage === "awaiting_code" ? handleVerifyCode : handleSetupLink} className="space-y-3">
              <fieldset disabled={stage === "awaiting_code"} className="space-y-3 disabled:opacity-40">
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">api_id</label>
                  <input
                    value={form.api_id}
                    onChange={(e) => setForm((f) => ({ ...f, api_id: e.target.value }))}
                    className="field-input w-full rounded-md px-3 py-2 text-sm"
                    placeholder="from my.telegram.org"
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">api_hash</label>
                  <input
                    value={form.api_hash}
                    onChange={(e) => setForm((f) => ({ ...f, api_hash: e.target.value }))}
                    className="field-input w-full rounded-md px-3 py-2 text-sm"
                    placeholder="32-character hash"
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">phone_number</label>
                  <input
                    value={form.phone}
                    onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
                    className="field-input w-full rounded-md px-3 py-2 text-sm"
                    placeholder="+91XXXXXXXXXX"
                    required
                  />
                </div>
              </fieldset>

              {stage === "awaiting_code" && (
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">
                    Verification code
                  </label>
                  <input
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    className="field-input w-full rounded-md px-3 py-2 text-sm"
                    placeholder="Sent to Telegram"
                    required
                  />
                </div>
              )}

              {linkError && <p className="text-xs text-[#ffb3ba]">{linkError}</p>}

              <button
                type="submit"
                disabled={linkBusy}
                className="btn-primary flex w-full items-center justify-center gap-2 rounded-md px-4 py-2.5 text-xs uppercase tracking-wider"
              >
                {stage === "awaiting_code" ? <CheckCircle2 size={14} /> : <Link2 size={14} />}
                {linkBusy
                  ? "Processing…"
                  : stage === "awaiting_code"
                  ? "Verify and link"
                  : "Initiate handshake"}
              </button>
            </form>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center gap-3 rounded-md border border-neon-dim/30 bg-neon-soft/40 p-3 text-sm text-neon-bright">
                <Radio size={16} className="animate-flicker" />
                Telegram linked to {form.phone || "your linked number"}.
              </div>
              <button
                type="button"
                onClick={handleUnlinkSession}
                disabled={unlinkBusy || engineBusy || canStop || phase === "stopping" || phase === "checking"}
                className="btn-danger flex w-full items-center justify-center gap-2 rounded-md px-4 py-2 text-xs uppercase tracking-wider"
              >
                <Unlink size={14} />
                {unlinkBusy ? "Clearing session…" : "Disconnect Telegram Session"}
              </button>
            </div>
          )}
        </GlassCard>

        {stage === "linked" && (
          <GlassCard
            eyebrow="Decision Gate :: Layers 3-6"
            title="Honeypot Persona"
            actions={
              <StatusPill tone={offline || phase==="failed" ? "danger" : engineRunning ? "active" : "idle"} pulse={engineRunning}>
                {offline ? "Offline" : stateLabel[phase]}
              </StatusPill>
            }
          >
            <div aria-live="polite" className="mb-2 text-sm text-neon-bright">
              {engineRunning ? "Active" : "Selected"} · {selectedPersona === "auto" ? "Auto" : selectedPersona}
            </div>
            <p className="mb-3 text-xs text-ink-dim">
              Pick a persona for the next incoming message. Auto lets the engine choose based on the scam tactic.
            </p>
            {engineStatusLoading ? <p className="text-xs text-ink-dim">Loading personas…</p> :
              <div className="mb-3 max-h-48 space-y-1.5 overflow-y-auto pr-1">
                {[{id:"auto"}, ...personas].map(p => (
                  <button key={p.id} type="button" aria-pressed={selectedPersona===p.id}
                    disabled={offline || engineBusy || unlinkBusy || !(canStart || engineRunning)}
                    onClick={() => choosePersona(p.id)}
                    className={`flex w-full items-center justify-between rounded-md border px-3 py-2 text-left text-xs transition-colors disabled:opacity-50 ${
                      selectedPersona===p.id ? "border-neon bg-neon-soft text-neon-bright" : "border-neon-dim/15 text-ink-dim hover:border-neon-dim/40"
                    }`}>
                    <span>
                      <span className="block font-display tracking-wide">{p.id==="auto" ? "Auto" : p.id}</span>
                      <span className="block text-[11px] text-ink-dim">{p.id==="auto" ? "Choose by tactic" : p.occupation+" (Age "+p.age+")"}</span>
                    </span>
                    {selectedPersona===p.id && <CheckCircle2 size={16}/>}
                  </button>
                ))}
              </div>}
            {engineError && <p role="alert" className="mb-2 text-xs text-[#ffb3ba]">{engineError}</p>}
            {offline && <p className="mb-2 text-xs text-warning">Status unavailable. Retrying…</p>}
            {phase==="failed" && <p className="mb-2 text-xs text-warning">Listener disconnected. Check Telegram and retry Start.</p>}
            {phase==="busy" && <p className="mb-2 text-xs text-warning">Another account is using the engine.</p>}
            <button type="button" onClick={() => controlEngine(canStop ? engineApi.stop : () => engineApi.boot(selectedPersona))}
              disabled={engineBusy || unlinkBusy || (!canStop && (!canStart || offline))}
              className={`${canStop ? "btn-danger" : "btn-primary"} flex w-full items-center justify-center gap-2 rounded-md px-4 py-2.5 text-xs uppercase tracking-wider`}>
              <Radio size={14}/>
              {engineBusy ? "Updating…" : canStop ? "Stop engine" : phase==="stopping" ? "Stopping…" : "Start engine"}
            </button>
            <p className="mt-2 text-xs text-ink-dim">Stopping keeps Telegram linked and your reports saved.</p>
          </GlassCard>
        )}

        <GlassCard eyebrow="Data Management" title="Wipe History">
          <p className="mb-3 text-xs text-ink-dim">
            Permanently deletes your intercepted chats, learning reviews and all saved report versions. This cannot be undone.
          </p>
          {!wipeConfirm ? (
            <button
              onClick={() => setWipeConfirm(true)}
              className="btn-danger flex w-full items-center justify-center gap-2 rounded-md px-4 py-2.5 text-xs uppercase tracking-wider"
            >
              <Trash2 size={14} />
              Wipe my data
            </button>
          ) : (
            <div className="space-y-2">
              <p className="flex items-center gap-1.5 text-xs text-warning">
                <ShieldAlert size={14} /> Confirm permanent deletion for "{user.username}"?
              </p>
              <div className="flex gap-2">
                <button
                  onClick={() => setWipeConfirm(false)}
                  className="btn-ghost flex-1 rounded-md px-4 py-2 text-xs uppercase tracking-wider"
                >
                  Cancel
                </button>
                <button
                  onClick={handleWipe}
                  disabled={wipeBusy}
                  className="btn-danger flex-1 rounded-md px-4 py-2 text-xs uppercase tracking-wider"
                >
                  {wipeBusy ? "Wiping…" : "Confirm wipe"}
                </button>
              </div>
            </div>
          )}
          {wipeStatus && (
            <p className={`mt-3 text-xs ${wipeStatus.tone === "ok" ? "text-neon-bright" : "text-[#ffb3ba]"}`}>
              {wipeStatus.message}
            </p>
          )}
        </GlassCard>
      </div>

      <div className="report-column min-w-0 space-y-4 max-lg:row-start-1">
        <div className="flex gap-2 text-xs">
          <button aria-pressed={reports} className={`${reports ? "btn-primary" : "btn-ghost"} flex-1 rounded-md py-3`} onClick={() => showReports(true)}>Intelligence Reports</button>
          <button aria-pressed={!reports} className={`${reports ? "btn-ghost" : "btn-primary"} flex-1 rounded-md py-3`} onClick={() => showReports(false)}>Chat Logs</button>
        </div>
        {reports ? <IntelligenceReports key={epoch} /> :
      <GlassCard
        eyebrow="Layer 4/5 :: Store"
        title="Intercepted Chat Logs"
        actions={<button className="btn-ghost rounded px-3 py-2 text-xs" onClick={() => refresh(n => n + 1)}>Refresh</button>}
      >
        <input type="search" aria-label="Search chats" className="mb-2 w-full rounded border border-neon-dim/30 bg-black/40 px-3 py-2 text-sm text-ink"
          placeholder="Search messages or last 4 digits of chat ID" value={query} onChange={e => setQuery(e.target.value)} />
        <p className="mb-3 text-xs text-ink-dim">Newest first · Refreshes every 5 seconds · {logs.length} turns</p>
        {logsError && <p role="alert" className="text-xs text-warning">{logsError}</p>}
        {logsLoading ? (
          <p className="text-sm text-ink-dim">Reading conversation store…</p>
        ) : search && !Object.keys(grouped).length ? (
          <p className="text-sm text-ink-dim">No matching messages.</p>
        ) : Object.keys(grouped).length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-10 text-center text-ink-dim">
            <PhoneCall size={22} />
            <p className="text-sm">No sessions intercepted yet.</p>
            <p className="text-xs">New private messages appear here while your engine is live.</p>
          </div>
        ) : (
          <div className="space-y-5">
            {Object.entries(grouped).map(([sessionId, turns]) => {
              const phoneNumber = turns[0]?.phone_number;
              return (
                <div key={sessionId} className="rounded-md border border-neon-dim/15 p-3">
                  <div className="mb-2 flex items-center justify-between">
                    <p className="text-[11px] uppercase tracking-wider text-ink-dim">
                      chat …{sessionId.slice(-4)}
                    </p>
                    <p className="text-[11px] uppercase tracking-wider text-neon-bright">
                      {phoneNumber ? phoneNumber : "number unavailable"}
                    </p>
                  </div>
                  <div className="space-y-2">
                    {turns.map((t, idx) => (
                      <div key={t.id ?? idx} className="flex items-start justify-between gap-3 text-sm [overflow-wrap:anywhere]">
                        <div>
                          <span
                            className={`mr-2 text-[11px] uppercase tracking-wider ${
                              t.sender?.toLowerCase() === "scammer" ? "text-[#ffb3ba]" : "text-neon-bright"
                            }`}
                          >
                            {t.sender==="scammer" ? "Incoming" : t.sender}
                          </span>
                          <span className="text-ink">{t.original_text || t.message}</span>
                          {t.original_text && t.original_text !== t.message &&
                            <p className="mt-1 text-xs text-ink-dim">Translation · {t.message}</p>}
                          {t.scam_probability != null && t.detected_language?.includes('translation failed') &&
                            <p className="mt-1 text-xs text-warning">Original scored · Translation failed · No reply</p>}
                          <time className="mt-1 block text-xs text-ink-dim" dateTime={t.timestamp}>
                            {t.timestamp && new Date(/[Z+]|-\d\d:\d\d$/.test(t.timestamp) ? t.timestamp : t.timestamp+"Z").toLocaleString()}
                          </time>
                          {t.id && t.sender==="scammer" && <MessageReview turn={t}/>}
                        </div>
                        {t.scam_probability == null ? <span className="text-xs text-warning">
                          {t.detected_language === 'pending' ? 'Pending' :
                            t.detected_language?.includes('translation failed') ? 'Translation failed' :
                            t.detected_language?.includes('scoring failed') ? 'Scoring failed' : 'Unscored'}
                        </span> : <ScamMeter value={t.scam_probability} />}
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </GlassCard>}
      </div>
    </div>
  );
}