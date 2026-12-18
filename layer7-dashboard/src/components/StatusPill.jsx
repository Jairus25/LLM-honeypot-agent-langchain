import React from "react";

const TONES = {
  active: "border-neon-dim/60 text-neon-bright bg-neon-soft",
  idle: "border-ink-faint/60 text-ink-dim bg-transparent",
  danger: "border-danger/50 text-[#ffb3ba] bg-danger-soft",
  warning: "border-warning/50 text-warning bg-warning-soft",
};

export default function StatusPill({ tone = "idle", pulse = false, children }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] uppercase tracking-wider ${TONES[tone]}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          tone === "active"
            ? "bg-neon"
            : tone === "danger"
            ? "bg-danger"
            : tone === "warning"
            ? "bg-warning"
            : "bg-ink-faint"
        } ${pulse ? "animate-flicker" : ""}`}
      />
      {children}
    </span>
  );
}
