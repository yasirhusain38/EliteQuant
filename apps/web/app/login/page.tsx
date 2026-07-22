"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "../../lib/auth";
import { useToast } from "../../components/Toast";

export default function LoginPage() {
  const { login, user } = useAuth();
  const { push } = useToast();
  const router = useRouter();
  const [email, setEmail] = useState("operator@elitequant.local");
  const [password, setPassword] = useState("papertrade");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  if (user) {
    return (
      <div className="card" style={{ maxWidth: 480, margin: "2rem auto" }}>
        <h2>Already signed in</h2>
        <p className="muted">Logged in as {user.email}</p>
        <button className="btn btn-primary" onClick={() => router.push("/")}>
          Go to dashboard
        </button>
      </div>
    );
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await login(email, password);
      push("Welcome back", "ok");
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
      push("Login failed", "err");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="card login-card">
        <div className="login-brand">
          <span className="logo">EQ</span>
          <div>
            <h1 style={{ margin: 0, fontSize: "1.35rem" }}>Sign in</h1>
            <p className="muted" style={{ margin: "0.25rem 0 0" }}>
              Demo operator access for the paper trading desk
            </p>
          </div>
        </div>
        <form onSubmit={(e) => void onSubmit(e)}>
          <div className="field">
            <label>Email</label>
            <input className="input" value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div className="field">
            <label>Password</label>
            <input
              className="input"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <button className="btn btn-primary" style={{ width: "100%" }} disabled={loading}>
            {loading ? "Signing in…" : "Sign in"}
          </button>
        </form>
        {error && <div className="error">{error}</div>}
        <div className="banner" style={{ marginTop: "1rem", marginBottom: 0 }}>
          Demo password: <code className="mono">papertrade</code> (any email). Not production
          auth — replace with Auth.js later.
        </div>
      </div>
    </div>
  );
}
