import React from "react";
import { PERSONA_DATA } from "../lib/personas";
import GlassCard from "./GlassCard";

export default function PersonaGallery() {
  return (
    <div className="mx-auto max-w-7xl px-5 py-8">
      <h1 className="font-display text-2xl tracking-widest text-neon-bright mb-8 glow-text">
        HONEYPOT_PERSONA_ROSTER
      </h1>
      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-6">
        {PERSONA_DATA.map((p) => (
          <GlassCard key={p.id} title={p.name} eyebrow={`${p.occupation} • ${p.age}`}>
            <div className="overflow-hidden rounded-md border border-neon-dim/20 mb-3 bg-black">
              {/* This img tag now correctly points to your .png files in public/ */}
              <img 
                src={p.img} 
                alt={p.name} 
                className="w-full h-48 object-cover opacity-90 hover:opacity-100 transition-opacity"
              />
            </div>
            <p className="text-xs text-ink-dim leading-relaxed">{p.description}</p>
          </GlassCard>
        ))}
      </div>
    </div>
  );
}