import React, { useState } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import { LogIn, TerminalSquare } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import MatrixRain from "../components/MatrixRain.jsx";
import BootSequence from "../components/BootSequence.jsx";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [bootDone, setBootDone] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const decoded = await login(username, password);
      // Determine where they should go based on their role
      const redirectTo = location.state?.from || 
        (decoded?.role === "developer" ? "/playground" : "/panel");
      // Force the browser to switch views immediately
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setError(
        err?.response?.data?.detail || "Authentication rejected. Check your credentials."
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center px-4">
      <MatrixRain />
      <div className="crt-overlay" />

      <div className="glass-panel w-full max-w-md rounded-lg p-7">
        <div className="mb-5 flex items-center gap-2">
          <TerminalSquare size={20} className="text-neon glow-text" />
          <h1 className="font-display text-lg tracking-[0.2em] text-neon-bright glow-text">
            LAYER_7 ACCESS
          </h1>
        </div>

        <div className="mb-5 min-h-35 rounded-md border border-neon-dim/15 bg-black/30 p-3">
          <BootSequence onDone={() => setBootDone(true)} />
        </div>

        <form
          onSubmit={handleSubmit}
          className={`space-y-4 transition-opacity duration-500 ${
            bootDone ? "opacity-100" : "pointer-events-none opacity-30"
          }`}
        >
          <div>
            <label htmlFor="username" className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">
              Operator ID
            </label>
            <input
              id="username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="field-input w-full rounded-md px-3 py-2 text-sm"
              placeholder="username"
              required
            />
          </div>
          <div>
            <label htmlFor="password" className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">
              Passphrase
            </label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="field-input w-full rounded-md px-3 py-2 text-sm"
              placeholder="••••••••••"
              required
            />
          </div>

          {error && <p className="text-xs text-[#ffb3ba]">{error}</p>}

          <button
            type="submit"
            disabled={busy}
            className="btn-primary flex w-full items-center justify-center gap-2 rounded-md px-4 py-2.5 text-xs uppercase tracking-wider"
          >
            <LogIn size={14} />
            {busy ? "Authenticating…" : "Establish session"}
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-ink-dim">
          No account on file?{" "}
          <Link to="/register" className="text-neon-bright hover:underline">
            Register access
          </Link>
        </p>
      </div>
    </div>
  );
}
