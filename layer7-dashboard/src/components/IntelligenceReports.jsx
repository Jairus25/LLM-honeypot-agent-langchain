import React, { useEffect, useState } from "react";
import { Download, Printer, RefreshCw, ShieldCheck } from "lucide-react";
import api from "../lib/api";
import GlassCard from "./GlassCard";
import "./reports.css";

const time = t => t ? new Date(/[Z+]|-\d\d:\d\d$/.test(t) ? t : t+"Z").toLocaleString() : "—";
const pct = n => n == null ? "—" : Number((n * 100).toFixed(2)) + "%";
const label = s => s.replaceAll("_"," ");
const modes = {ai:"AI assisted", rules:"Rules only", retained:"AI unavailable · prior result retained", unknown:"Imported"};
const sources = {live:"Telegram", import:"Imported", retry:"Reanalysis"};
const states = {
  processing:"Analyzing locally. This can take several minutes. You can leave this page.",
  interrupted:"Analysis stopped before completion. Reanalyze to try again.",
  failed:"Analysis failed. Check the API logs and reanalyze.",
  legacy:"This older report contains Layer 5 only. Reanalyze to add a new threat assessment."
};
function download(data) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)], {type:"application/json"}));
  a.download = "intelligence-"+data.id+".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function Layer({title,mode,children}) {
  return <section className="space-y-3 border-t border-neon-dim/25 pt-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-display text-base text-neon-bright">{title}</h3>
      <span className={mode === "ai" ? "text-neon" : "text-warning"}>{modes[mode]}</span>
    </div>
    {children}
  </section>;
}

function Snapshot({data:r}) {
  const t = r.threat;
  const items = Object.entries(r.entities).filter(([,values]) => values.length);
  const events = Object.entries(r.timeline).filter(([,value]) => value);
  return <article className="space-y-5 text-sm leading-relaxed text-ink [overflow-wrap:anywhere]">
    <div className="flex flex-wrap items-center gap-5 rounded-lg border border-neon-dim/25 bg-black/35 p-4">
      {t && <div className="text-center" style={{color:({CRITICAL:"#ff7887", HIGH:"#ffac78", MEDIUM:"#ffdc84"})[t.severity] || "#75ffbd"}}>
        <div className="relative grid size-24 place-items-center" aria-label="Threat score">
          <svg viewBox="0 0 100 100" className="absolute inset-0 -rotate-90" aria-hidden="true">
            <circle cx="50" cy="50" r="45" fill="none" stroke="currentColor" strokeOpacity=".14" strokeWidth="6"/>
            <circle cx="50" cy="50" r="45" pathLength="100" fill="none" stroke="currentColor" strokeWidth="6" strokeLinecap="round" strokeDasharray={t.score+" 100"}/>
          </svg>
          <div><strong className="text-xl">{t.score}</strong><br/><span className="text-xs">Risk / 100</span></div>
        </div>
        <b className="text-xs tracking-widest">{t.severity}</b>
      </div>}
      <div className="min-w-0 flex-1 basis-48">
        <div className="text-xs text-ink-dim">#{r.id} · Chat …{r.chat_suffix} · {sources[r.source]} · {time(r.saved_at)}</div>
        <h2 className="my-2 font-display text-xl text-neon-bright">{r.scam_type && r.scam_type !== "unknown" ? r.scam_type : "Unclassified scam"}</h2>
        <div>{pct(r.probability)} scam probability</div>
        <div className="text-xs text-ink-dim">{r.persona} · {r.turns} turns · Captured {time(r.captured_at)}</div>
      </div>
    </div>
    {states[r.state] && <p role="status" className="text-warning">{states[r.state]}</p>}
    <Layer title="Layer 5 · Intelligence extraction" mode={r.mode}>
      <p>{r.note}</p>
      <div className="flex flex-wrap gap-2">{r.tactics.map(v=><span key={v} className="rounded border border-neon-dim/30 px-2 py-1 text-xs text-neon-bright">{label(v)}</span>)}</div>
      <div className="text-xs text-ink-dim">Indicators · {items.map(([k,v])=> k==="bank_names" ? "Bank terms — "+v.join(", ") : label(k)+" ("+v.length+" masked)").join(" · ") || "None detected"}</div>
      {!!events.length && <details><summary className="cursor-pointer text-neon-bright">Conversation timeline</summary>
        {events.map(([k,v])=><div key={k} className="mt-3 border-l border-neon-dim pl-3"><div className="text-xs uppercase text-ink-dim">{label(k)}</div>{v}</div>)}
      </details>}
    </Layer>
    {t && <Layer title="Layer 6 · Threat assessment" mode={t.mode}>
      <p>{t.summary}</p>
      <div className="rounded border-l-2 border-neon bg-neon/5 p-3"><h4 className="mb-1 text-xs uppercase tracking-widest text-neon-bright">Recommended action</h4>{t.action}</div>
      <div className="grid grid-cols-3 gap-2 text-xs">{["urgency_score","authority_score","question_skip_rate"].map(k=>
        <div key={k} className="rounded bg-black/30 p-2"><div className="text-ink-dim">{label(k)}</div>{pct(t.behavior[k])}</div>)}</div>
      <p className="text-xs text-ink-dim">Campaign matches · {t.linked} linked sessions · {t.shared} shared indicators</p>
    </Layer>}
  </article>;
}

export default function IntelligenceReports(){
  const [rows,setRows] = useState(null);
  const [selected,select] = useState(null);
  const [data,setData] = useState(null);
  const [error,setError] = useState("");
  const [retryError,setRetryError] = useState("");
  const [busy,setBusy] = useState(false);
  const [tick,refresh] = useState(0);
  useEffect(()=>{
    let stopped=false, timer;
    async function load(){
      try {
        const {data:list} = await api.get("/reports");
        if(stopped) return;
        const row = list.find(x=>x.id===selected) || list[0];
        const snapshot = row ? (await api.get("/reports/"+row.id)).data : null;
        if(stopped) return;
        setRows(list);
        setData(snapshot);
        setError("");
      } catch {
        if(!stopped) { setError("Could not load reports. Check your API connection and refresh."); setData(null); }
      } finally {
        if(!stopped) timer=setTimeout(load,8000);
      }
    }
    load();
    return ()=>{stopped=true;clearTimeout(timer);};
  },[selected,tick]);
  async function retry(){
    setBusy(true);
    setRetryError("");
    try {
      const res = await api.post("/reports/"+data.id+"/reanalyze");
      setData(null);
      select(res.data.id);
    } catch(e) {
      setRetryError(e.response?.status===409 ? "An analysis is already running." : "Could not start analysis. Refresh to check its status.");
    } finally {setBusy(false);}
  }
  return <GlassCard className="archive" eyebrow="Telegram · Local archive" title="Intelligence Reports"
    actions={<button aria-label="Refresh reports" className="btn-ghost rounded p-2" onClick={()=>refresh(n=>n+1)}><RefreshCw size={15}/></button>}>
    {error ? <p role="alert">{error}</p> : !rows ? "Loading reports…" : !rows.length ?
      <div className="py-10 text-center text-sm text-ink-dim"><ShieldCheck className="mx-auto mb-4 text-neon" size={36}/>No saved reports yet. Reports appear here automatically when Layer 5 saves a flagged Telegram conversation.</div> :
      <div className="space-y-4">
        <label className="block text-xs text-ink-dim print:hidden">{rows.length} saved {rows.length===1?"version":"versions"} · Newest first
          <select disabled={busy} className="mt-2 block w-full rounded border border-neon-dim/40 bg-[#06120d] p-3 text-ink" value={data?.id || selected || ""} onChange={e=>{setData(null);setRetryError("");select(Number(e.target.value));}}>
            {rows.map(x=><option key={x.id} value={x.id}>#{x.id} · {time(x.saved_at)} · …{x.chat_suffix} · {x.persona} · {x.severity || x.state} · {sources[x.source]}</option>)}
          </select>
        </label>
        {data ? <>
          {data.id !== rows[0]?.id && <button className="text-xs text-neon-bright underline print:hidden" onClick={()=>{select(null);setData(null);setRetryError("");}}>Show latest report</button>}
          <Snapshot data={data}/>
          <div className="flex flex-wrap gap-2 border-t border-neon-dim/25 pt-4 text-xs print:hidden">
            <button className="btn-primary rounded px-4 py-2" disabled={busy || rows.some(x=>x.state==="processing")} onClick={retry}>Reanalyze</button>
            <button className="btn-ghost flex items-center gap-2 rounded px-3 py-2" onClick={()=>download(data)}><Download size={14}/>JSON</button>
            <button className="btn-ghost flex items-center gap-2 rounded px-3 py-2" onClick={()=>window.print()}><Printer size={14}/>Print / PDF</button>
          </div>
          <p className="text-xs text-ink-dim print:hidden">Reanalysis saves a new version without sending Telegram messages. Keep exports private.</p>
          {retryError && <p role="alert">{retryError}</p>}
        </> : "Loading version…"}
      </div>}
  </GlassCard>;
}
