import React from "react";
import { AlertTriangle } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";

export default function SessionTerminatedModal() {
  const { dismissSessionExpired } = useAuth();
  const navigate = useNavigate();

  function handleReauth() {
    dismissSessionExpired();
    navigate("/login", { replace: true });
  }

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center bg-black/80 p-4"
      role="alertdialog"
      aria-modal="true"
      aria-label="Session terminated"
    >
      <div className="glass-panel w-full max-w-sm rounded-lg border-danger/40 p-6 text-center">
        <AlertTriangle size={28} className="mx-auto mb-3 text-danger" />
        <h2 className="font-display text-sm uppercase tracking-[0.25em] text-[#ffb3ba]">
          Session Terminated
        </h2>
        <p className="mt-3 text-sm text-ink-dim">
          Your 12-hour access token has expired. Sign in again to resume monitoring.
        </p>
        <button
          onClick={handleReauth}
          className="btn-primary mt-5 w-full rounded-md px-4 py-2 text-xs uppercase tracking-wider"
        >
          Return to login
        </button>
      </div>
    </div>
  );
}
