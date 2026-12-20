import React, { useState } from "react";
import { X, KeyRound } from "lucide-react";
import { userApi } from "../lib/api";

export default function SettingsModal({ onClose }) {
  const [apiId, setApiId] = useState("");
  const [apiHash, setApiHash] = useState("");
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);

  async function handleSave(e) {
    e.preventDefault();
    setBusy(true);
    setStatus(null);
    try {
      await userApi.updateSettings(apiId, apiHash);
      setStatus({ tone: "ok", message: "Credentials updated." });
    } catch (err) {
      setStatus({
        tone: "error",
        message:
          err?.response?.data?.detail || "Could not save credentials. Check the values and retry.",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Settings"
    >
      <div className="glass-panel w-full max-w-md rounded-lg p-6">
        <div className="mb-5 flex items-center justify-between border-b border-neon-dim/20 pb-3">
          <div className="flex items-center gap-2">
            <KeyRound size={16} className="text-neon" />
            <h2 className="font-display text-sm uppercase tracking-[0.2em] text-neon-bright glow-text">
              Credential Settings
            </h2>
          </div>
          <button onClick={onClose} aria-label="Close settings" className="btn-ghost rounded-md p-1.5">
            <X size={16} />
          </button>
        </div>

        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label htmlFor="new_api_id" className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">
              api_id
            </label>
            <input
              id="new_api_id"
              value={apiId}
              onChange={(e) => setApiId(e.target.value)}
              placeholder="Numeric ID from my.telegram.org"
              className="field-input w-full rounded-md px-3 py-2 text-sm"
              required
            />
          </div>
          <div>
            <label htmlFor="new_api_hash" className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">
              api_hash
            </label>
            <input
              id="new_api_hash"
              value={apiHash}
              onChange={(e) => setApiHash(e.target.value)}
              placeholder="32-character hash string"
              className="field-input w-full rounded-md px-3 py-2 text-sm"
              required
            />
          </div>

          {status && (
            <p
              className={`text-xs ${status.tone === "ok" ? "text-neon-bright" : "text-[#ffb3ba]"}`}
            >
              {status.message}
            </p>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="btn-ghost rounded-md px-4 py-2 text-xs uppercase tracking-wider">
              Cancel
            </button>
            <button type="submit" disabled={busy} className="btn-primary rounded-md px-4 py-2 text-xs uppercase tracking-wider">
              {busy ? "Saving…" : "Save changes"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
