import React from "react";

export default function GlassCard({ title, eyebrow, actions, children, className = "" }) {
  return (
    <section className={`glass-panel rounded-lg p-5 ${className}`}>
      {(title || actions) && (
        <header className="mb-4 flex items-start justify-between gap-3 border-b border-neon-dim/20 pb-3">
          <div>
            {eyebrow && (
              <p className="mb-1 text-[11px] uppercase tracking-[0.2em] text-ink-dim">
                {eyebrow}
              </p>
            )}
            {title && (
              <h2 className="font-display text-base tracking-wide text-neon-bright glow-text">
                {title}
              </h2>
            )}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}
