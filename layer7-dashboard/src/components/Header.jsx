import React, { useState } from "react";
import { Settings, LogOut, TerminalSquare, ShieldCheck, FlaskConical, Home, Users } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import SettingsModal from "./SettingsModal.jsx";
import { useNavigate } from "react-router-dom";

export default function Header() {
  const { user, logout } = useAuth();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const isDeveloper = user?.role === "developer";
  const navigate = useNavigate();

  // Dynamic Home Routing based on user role
  const goHome = () => {
    navigate(isDeveloper ? "/playground" : "/panel");
  };

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-neon-dim/20 bg-void/70 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
          {/* Interactive Logo */}
          <div 
            onClick={goHome} 
            className="flex items-center gap-3 cursor-pointer hover:opacity-80 transition-opacity"
          >
            <TerminalSquare size={22} className="text-neon glow-text" />
            <div className="leading-tight">
              <p className="font-display text-sm tracking-[0.25em] text-neon-bright glow-text">
                LAYER_7
              </p>
              <p className="text-[10px] uppercase tracking-[0.2em] text-ink-dim">
                Honeypot Command Console
              </p>
            </div>
          </div>

          <div className="flex items-center gap-4">
            <span className="hidden items-center gap-1.5 text-[11px] uppercase tracking-wider text-ink-dim sm:flex">
              {isDeveloper ? (
                <FlaskConical size={14} className="text-neon" />
              ) : (
                <ShieldCheck size={14} className="text-neon" />
              )}
              {user?.username} :: {isDeveloper ? "developer" : "operator"}
            </span>

            {/* Home Button */}
            <button
              onClick={goHome}
              className="btn-ghost flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs uppercase tracking-wider"
            >
              <Home size={14} />
              <span className="hidden sm:inline">Home</span>
            </button>

            {/* Gallery Button */}
            <button
              onClick={() => navigate("/gallery")}
              className="btn-ghost flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs uppercase tracking-wider"
            >
              <Users size={14} />
              <span className="hidden sm:inline">Gallery</span>
            </button>

            <button
              onClick={() => setSettingsOpen(true)}
              className="btn-ghost flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs uppercase tracking-wider"
              aria-label="Open settings"
            >
              <Settings size={14} />
              <span className="hidden sm:inline">Settings</span>
            </button>

            <button
              onClick={logout}
              className="btn-danger flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs uppercase tracking-wider"
            >
              <LogOut size={14} />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </div>
      </header>

      {settingsOpen && <SettingsModal onClose={() => setSettingsOpen(false)} />}
    </>
  );
}
