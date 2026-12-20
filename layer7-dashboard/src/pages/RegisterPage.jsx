import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { UserPlus, ShieldCheck, FlaskConical } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import MatrixRain from "../components/MatrixRain.jsx";

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("user");
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(false);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await register(username, password, role);
      setSuccess(true);
      setTimeout(() => navigate("/login"), 1200);
    } catch (err) {
      setError(err?.response?.data?.detail || "Registration failed. Try a different operator ID.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center px-4">
      <MatrixRain intensity={0.7} />
      <div className="crt-overlay" />

      <div className="glass-panel w-full max-w-md rounded-lg p-7">
        <div className="mb-5 flex items-center gap-2">
          <UserPlus size={20} className="text-neon glow-text" />
          <h1 className="font-display text-lg tracking-[0.2em] text-neon-bright glow-text">
            NEW OPERATOR
          </h1>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="reg_username" className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">
              Operator ID
            </label>
            <input
              id="reg_username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="field-input w-full rounded-md px-3 py-2 text-sm"
              placeholder="username"
              required
            />
          </div>
          <div>
            <label htmlFor="reg_password" className="mb-1 block text-[11px] uppercase tracking-wider text-ink-dim">
              Passphrase
            </label>
            <input
              id="reg_password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="field-input w-full rounded-md px-3 py-2 text-sm"
              placeholder="minimum 8 characters"
              required
              minLength={8}
            />
          </div>

          <div>
            <p className="mb-2 text-[11px] uppercase tracking-wider text-ink-dim">Access profile</p>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setRole("user")}
                className={`flex flex-col items-center gap-1.5 rounded-md border px-3 py-3 text-xs transition-colors ${
                  role === "user"
                    ? "border-neon-dim bg-neon-soft text-neon-bright"
                    : "border-neon-dim/20 text-ink-dim hover:border-neon-dim/50"
                }`}
              >
                <ShieldCheck size={16} />
                Consumer
              </button>
              <button
                type="button"
                onClick={() => setRole("developer")}
                className={`flex flex-col items-center gap-1.5 rounded-md border px-3 py-3 text-xs transition-colors ${
                  role === "developer"
                    ? "border-neon-dim bg-neon-soft text-neon-bright"
                    : "border-neon-dim/20 text-ink-dim hover:border-neon-dim/50"
                }`}
              >
                <FlaskConical size={16} />
                Developer
              </button>
            </div>
          </div>

          {error && <p className="text-xs text-[#ffb3ba]">{error}</p>}
          {success && <p className="text-xs text-neon-bright">Account created. Redirecting to login…</p>}

          <button
            type="submit"
            disabled={busy}
            className="btn-primary flex w-full items-center justify-center gap-2 rounded-md px-4 py-2.5 text-xs uppercase tracking-wider"
          >
            {busy ? "Provisioning…" : "Create account"}
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-ink-dim">
          Already registered?{" "}
          <Link to="/login" className="text-neon-bright hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
