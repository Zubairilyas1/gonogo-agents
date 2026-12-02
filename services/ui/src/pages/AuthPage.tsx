import { motion } from "motion/react";
import { type FormEvent, useState } from "react";
import { Api } from "../api";
import { Hero3D } from "../components/Scene3D";

const POINTS = [
  ["Evidence first", "Every score cites real sources from Hacker News, GitHub and YC."],
  ["Agents that argue", "An Ideator and a Skeptic debate before anything is ranked."],
  ["A verdict you can audit", "Deterministic rules decide GO, PIVOT or NO-GO, never a model."],
];

interface Props {
  api: Api;
  onLoggedIn: (token: string) => void;
}

/** Log in, or register and then log in. */
export function AuthPage({ api, onLoggedIn }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    setBusy(true);
    try {
      if (mode === "register") await api.register(email, password);
      onLoggedIn(await api.login(email, password));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  const title = mode === "login" ? "Log in" : "Register";
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.15fr_1fr]">
      <section className="relative hidden overflow-hidden border-r border-[var(--color-line)] lg:block">
        <div className="absolute inset-0">
          <Hero3D />
        </div>
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-gradient-to-r from-[var(--color-ink-950)] via-[rgb(5_6_10/0.75)] to-transparent"
        />
        <div className="pointer-events-none relative flex h-full flex-col justify-between p-12">
          <div className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-[#8b7cff] to-[#22d3ee]">
              <div className="h-3.5 w-3.5 rounded-full border-2 border-white/90" />
            </div>
            <span className="font-semibold">GoNoGo</span>
          </div>
          <div className="grid max-w-lg gap-6">
            <p className="eyebrow">Multi-agent idea validation</p>
            <p className="gradient-text text-5xl leading-[1.05] font-semibold tracking-tight">
              Know if your idea is worth building.
            </p>
            <div className="grid gap-4">
              {POINTS.map(([head, text], i) => (
                <motion.div
                  key={head}
                  initial={{ opacity: 0, x: -12 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.3 + i * 0.12 }}
                  className="flex gap-3"
                >
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--color-accent-2)] shadow-[0_0_12px_var(--color-accent-2)]" />
                  <p className="text-sm text-[var(--color-muted)]">
                    <span className="font-semibold text-[var(--color-text)]">{head}.</span> {text}
                  </p>
                </motion.div>
              ))}
            </div>
          </div>
          <p className="text-xs text-[var(--color-faint)]">FAST NUCES · CS4032 Software Construction and Development</p>
        </div>
      </section>

      <section className="grid place-items-center p-6">
        <motion.form
          onSubmit={submit}
          aria-label={title}
          className="glass panel w-full max-w-sm !gap-5 !p-8"
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, ease: "easeOut" }}
        >
          <div className="grid gap-1.5">
            <h2>{mode === "login" ? "Log in" : "Create an account"}</h2>
            <p className="text-sm text-[var(--color-muted)]">
              {mode === "login" ? "Welcome back. Pick up where you left off." : "Free for students. Takes ten seconds."}
            </p>
          </div>
          <label>
            Email
            <input type="email" required value={email} placeholder="you@university.edu" onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label>
            Password
            <input
              type="password"
              required
              value={password}
              placeholder="At least 8 characters"
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <button type="submit" disabled={busy} className="w-full">
            {title}
          </button>
          <button type="button" className="btn-ghost w-full" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "No account? Register" : "Have an account? Log in"}
          </button>
        </motion.form>
      </section>
    </div>
  );
}
