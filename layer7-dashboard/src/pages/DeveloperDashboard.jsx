import React, { useMemo, useState, useRef, useEffect } from "react";
import { Send, RefreshCcw, FlaskConical, Cpu } from "lucide-react";
import GlassCard from "../components/GlassCard.jsx";
import StatusPill from "../components/StatusPill.jsx";
import { developerApi } from "../lib/api";

const PERSONAS = [
  { id: "Margaret", desc: "Elderly, easily confused, tech-illiterate" },
  { id: "Raj", desc: "Tech-support skeptic, asks for credentials back" },
  { id: "Chloe", desc: "Naive romance / crypto target" },
  { id: "Arthur", desc: "Cautious investment-scheme mark" },
  { id: "Sam", desc: "Eager job-offer applicant" },
  { id: "Linda", desc: "Package-delivery worrier" },
  { id: "Kevin", desc: "Refund / account-dispute victim" },
  { id: "Betty", desc: "Excitable lottery winner" },
  { id: "David", desc: "Nervous about tax authorities" },
  { id: "Susan", desc: "Generous charity donor" },
  { id: "Mark", desc: "Panicked extortion target" },
  { id: "George", desc: "Worried family-emergency responder" },
];

function newSessionId() {
  return `sandbox-${Math.random().toString(36).slice(2, 10)}`;
}

// 🟢 NEW: Color-codes the classifier readout by engagement threshold, mirroring
// ScamMeter's tone logic on the Consumer dashboard so both surfaces agree
// visually on what "hot" looks like.
function tacticTone(pScam) {
  if (pScam >= 0.7) return "text-[#ffb3ba]";
  if (pScam >= 0.35) return "text-warning";
  return "text-ink-dim";
}

export default function DeveloperDashboard() {
  const [persona, setPersona] = useState(PERSONAS[0].id);
  const [sessionId, setSessionId] = useState(newSessionId());
  const [message, setMessage] = useState("");
  const [transcript, setTranscript] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const scrollRef = useRef(null);

  const activePersona = useMemo(() => PERSONAS.find((p) => p.id === persona), [persona]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [transcript]);

  function resetSession() {
    setSessionId(newSessionId());
    setTranscript([]);
    setError(null);
  }

  async function handleSend(e) {
    e.preventDefault();
    if (!message.trim()) return;
    const outgoing = { speaker: "scammer_script", text: message };
    setTranscript((t) => [...t, outgoing]);
    setMessage("");
    setBusy(true);
    setError(null);
    try {
      const { data } = await developerApi.sandboxTurn(persona, outgoing.text, sessionId);
      // 🟢 NEW: backend now returns real ml_model signal + Layer 3 engagement
      // decision alongside the reply, instead of just agent_response — surface it.
      setTranscript((t) => [
        ...t,
        {
          speaker: persona,
          text: data.agent_response,
          pScam: data.scam_probability,
          tactic: data.manipulation_strategy,
          engaged: data.engaged,
        },
      ]);
    } catch (err) {
      const timedOut = ["ECONNABORTED", "ETIMEDOUT"].includes(err?.code) || err?.response?.status === 504;
      setError(timedOut
        ? "The sandbox timed out. The agent may still be working. Check the API logs before resending."
        : err?.response?.data?.detail || "Sandbox turn failed. Check the layer7-api logs.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto grid max-w-6xl gap-5 px-5 py-6 lg:grid-cols-[320px_1fr]">
      <GlassCard
        eyebrow="Air-gapped :: no live Telegram link"
        title="Persona Roster"
        actions={<StatusPill tone="active">sandboxed</StatusPill>}
      >
        <div className="max-h-[65vh] space-y-1.5 overflow-y-auto pr-1">
          {PERSONAS.map((p) => (
            <button
              key={p.id}
              onClick={() => setPersona(p.id)}
              className={`w-full rounded-md border px-3 py-2 text-left text-xs transition-colors ${
                persona === p.id
                  ? "border-neon-dim bg-neon-soft text-neon-bright"
                  : "border-neon-dim/15 text-ink-dim hover:border-neon-dim/40"
              }`}
            >
              <span className="block font-display tracking-wide">{p.id}</span>
              <span className="block text-[11px] text-ink-dim">{p.desc}</span>
            </button>
          ))}
        </div>
      </GlassCard>

      <GlassCard
        eyebrow={`session :: ${sessionId}`}
        title={
          <span className="flex items-center gap-2">
            <FlaskConical size={15} /> Persona Playground — {activePersona?.id}
          </span>
        }
        actions={
          <button
            onClick={resetSession}
            className="btn-ghost flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs uppercase tracking-wider"
          >
            <RefreshCcw size={13} /> New session
          </button>
        }
      >
        <div
          ref={scrollRef}
          className="mb-3 h-[50vh] space-y-3 overflow-y-auto rounded-md border border-neon-dim/15 bg-black/30 p-3"
        >
          {transcript.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-ink-dim">
              <Cpu size={22} />
              <p className="text-sm">Feed a mocked scam string to test {activePersona?.id}'s response.</p>
              <p className="text-[11px] opacity-70">
                Routed through the real ml_model classifier, not a keyword stub.
              </p>
            </div>
          ) : (
            transcript.map((t, idx) => (
              <div
                key={idx}
                className={`max-w-[85%] rounded-md border px-3 py-2 text-sm ${
                  t.speaker === "scammer_script"
                    ? "ml-auto border-danger/30 bg-danger-soft/40 text-[#ffd7db]"
                    : "border-neon-dim/30 bg-neon-soft/40 text-neon-bright"
                }`}
              >
                <p className="mb-1 text-[10px] uppercase tracking-wider opacity-70">{t.speaker}</p>
                {t.text}
                {/* 🟢 NEW: classifier readout, only present on agent turns since
                    the backend only returns it alongside agent_response */}
                {typeof t.pScam === "number" && (
                  <p className={`mt-1.5 text-[10px] uppercase tracking-wider ${tacticTone(t.pScam)}`}>
                    p_scam={t.pScam.toFixed(2)} · tactic={t.tactic} ·{" "}
                    {t.engaged ? "engaged" : "observing"}
                  </p>
                )}
              </div>
            ))
          )}
        </div>

        {error && <p className="mb-2 text-xs text-[#ffb3ba]">{error}</p>}

        <form onSubmit={handleSend} className="flex gap-2">
          <input
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Paste a mocked scam message…"
            className="field-input flex-1 rounded-md px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={busy}
            className="btn-primary flex items-center gap-2 rounded-md px-4 py-2 text-xs uppercase tracking-wider"
          >
            <Send size={14} />
            {busy ? "Waiting…" : "Send"}
          </button>
        </form>
      </GlassCard>
    </div>
  );
}
