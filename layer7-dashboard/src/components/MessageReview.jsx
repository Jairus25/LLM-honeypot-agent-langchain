import React, {useState} from "react";
import api from "../lib/api";

export default function MessageReview({turn}) {
  const [language,setLanguage] = useState(turn.reviewed_language || "");
  const [verdict,setVerdict] = useState(turn.verdict || "");
  const [status,setStatus] = useState(turn.reviewed_language || turn.verdict ? "Reviewed" : "");
  const busy = status==="Saving…";
  async function save(clear) {
    setStatus("Saving…");
    const labels = {language:clear ? null : language || null,verdict:clear ? null : verdict || null};
    try {
      await api.put("/learning/"+turn.id,labels);
      if(clear) {setLanguage("");setVerdict("");}
      setStatus(clear ? "Review removed" : "Saved for future messages");
    } catch {
      setStatus("Could not save. Try again.");
    }
  }
  const style = "rounded border border-neon-dim/40 bg-[#06120d] px-2 py-1.5";
  return <details className="mt-2 text-xs text-ink-dim">
    <summary className="cursor-pointer text-neon-bright">Review for learning {status && "· "+status}</summary>
    {turn.original_text && <p className="my-2 [overflow-wrap:anywhere]">Original · {turn.original_text} · Detected {turn.detected_language}</p>}
    <p className="my-2">Reviews teach your account from the next message. After 3 distinct examples of each verdict, a local classifier also learns broader patterns. Leave uncertain fields blank.</p>
    <fieldset className="flex flex-wrap gap-2" disabled={busy}>
      {turn.original_text && <select className={style} aria-label="Original language" value={language} onChange={e=>{setLanguage(e.target.value);setStatus("Unsaved");}}>
        <option value="">Language</option>
        <option value="eng_Latn">English</option>
        <option value="hinglish">Hindi / Hinglish</option>
        <option value="tanglish">Tamil / Tanglish</option>
        <option value="banglish">Bengali / Banglish</option>
      </select>}
      <select className={style} aria-label="Verdict" value={verdict} onChange={e=>{setVerdict(e.target.value);setStatus("Unsaved");}}>
        <option value="">Verdict</option><option value="legitimate">Legitimate</option><option value="scam">Scam</option>
      </select>
      <button className="btn-primary rounded px-3" disabled={!language&&!verdict} onClick={()=>save(false)}>Save review</button>
      <button className="btn-ghost rounded px-2" onClick={()=>save(true)}>Clear review</button>
    </fieldset>
  </details>;
}
