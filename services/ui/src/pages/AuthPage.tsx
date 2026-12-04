import {
  AnimatePresence,
  motion,
  useMotionTemplate,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useTransform,
} from "motion/react";
import { type FormEvent, type MouseEvent, useState } from "react";
import { Api } from "../api";
import { BrandMark } from "../App";
import { CelestialHorizon } from "../components/auth/CelestialHorizon";
import { FLUID_SPRING, QUIET_SPRING, TACTILE_SPRING } from "../motion";
import { type Theme, ThemeToggle } from "../theme";

interface Props {
  api: Api;
  onLoggedIn: (token: string) => void;
  initialMode?: "login" | "register";
  initialEmail?: string;
  onBack?: () => void;
  theme?: Theme;
  onThemeChange?: (next: Theme) => void;
}

/** Password readiness score (0–4) for the Register strength meter. */
function passwordStrength(pw: string): { score: number; label: string } {
  if (!pw) return { score: 0, label: "At least 8 characters" };
  let score = 0;
  if (pw.length >= 4) score += 1;
  if (pw.length >= 8) score += 1;
  if (pw.length >= 8 && /[A-Z]/.test(pw) && /[a-z0-9]/.test(pw)) score += 1;
  if (pw.length >= 12 || (pw.length >= 8 && /[^A-Za-z0-9]/.test(pw))) score += 1;
  if (pw.length < 8) return { score: Math.min(score, 1), label: `${8 - pw.length} more characters needed` };
  if (score === 2) return { score: 2, label: "Good" };
  if (score === 3) return { score: 3, label: "Strong" };
  return { score: 4, label: "Very strong" };
}

function MailIcon() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-4 w-4 shrink-0 text-[var(--text-tertiary)] transition-colors duration-200 group-focus-within:text-[var(--accent)]"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <rect x="3" y="5" width="18" height="14" rx="2.5" />
      <path d="m4 7 8 6 8-6" />
    </svg>
  );
}

function LockIcon() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-4 w-4 shrink-0 text-[var(--text-tertiary)] transition-colors duration-200 group-focus-within:text-[var(--accent)]"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <rect x="5" y="11" width="14" height="10" rx="2.5" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
    </svg>
  );
}

function EyeIcon({ visible }: { visible: boolean }) {
  return visible ? (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-4 w-4"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  ) : (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-4 w-4"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M10.7 5.1A10.6 10.6 0 0 1 12 5c6.5 0 10 7 10 7a18.2 18.2 0 0 1-3.2 4.3" />
      <path d="M6.6 6.6A17.7 17.7 0 0 0 2 12s3.5 7 10 7a9.7 9.7 0 0 0 4.8-1.3" />
      <path d="m3 3 18 18" />
    </svg>
  );
}

function ModeBadgeIcon({ mode }: { mode: "login" | "register" }) {
  return (
    <div
      aria-hidden
      style={{ perspective: "600px" }}
      className="mx-auto grid h-14 w-14 place-items-center rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-elevated)] shadow-[inset_0_1px_0_var(--highlight-top),0_10px_24px_-12px_rgb(0_0_0/0.6)]"
    >
      <AnimatePresence mode="wait">
        <motion.div
          key={mode}
          initial={{ opacity: 0, rotateY: -75, scale: 0.88 }}
          animate={{ opacity: 1, rotateY: 0, scale: 1 }}
          exit={{ opacity: 0, rotateY: 75, scale: 0.88 }}
          transition={TACTILE_SPRING}
          className="text-[var(--accent)]"
        >
          {mode === "login" ? (
            <svg
              viewBox="0 0 24 24"
              className="h-5 w-5"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.85}
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4" />
              <path d="M10 17l5-5-5-5" />
              <path d="M15 12H3" />
            </svg>
          ) : (
            <svg
              viewBox="0 0 24 24"
              className="h-5 w-5"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.85}
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
              <circle cx="9" cy="7" r="4" />
              <path d="M19 8v6M16 11h6" />
            </svg>
          )}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

/** Pure, distraction-free Auth page set over the Celestial Horizon (Astral Night ↔ Sunlit Alpine Dawn). */
export function AuthPage({
  api,
  onLoggedIn,
  initialMode = "login",
  initialEmail = "",
  onBack,
  theme = "dark",
  onThemeChange,
}: Props) {
  const reduce = useReducedMotion();
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [fieldFocused, setFieldFocused] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const mx = useMotionValue(0);
  const my = useMotionValue(0);
  const gx = useMotionValue(50);
  const gy = useMotionValue(0);

  const sx = useSpring(mx, { stiffness: 140, damping: 24 });
  const sy = useSpring(my, { stiffness: 140, damping: 24 });

  const cardRotateX = useTransform(sy, [-0.5, 0.5], [1.6, -1.6]);
  const cardRotateY = useTransform(sx, [-0.5, 0.5], [-1.8, 1.8]);
  const topSpotlight = useMotionTemplate`radial-gradient(320px circle at ${gx}% ${gy}%, var(--accent-soft), transparent 72%)`;

  function handleMouseMove(e: MouseEvent<HTMLDivElement>) {
    if (reduce) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    mx.set(px - 0.5);
    my.set(py - 0.5);
    gx.set(Math.round(px * 100));
    gy.set(Math.round(py * 100));
  }

  function handleMouseLeave() {
    mx.set(0);
    my.set(0);
    gx.set(50);
    gy.set(0);
  }

  function switchMode(next: "login" | "register") {
    if (busy || next === mode) return;
    setMode(next);
    setError(null);
    setPassword("");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (!email.trim()) {
      setError("Please enter your email address.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    setBusy(true);
    let registered = false;
    try {
      if (mode === "register") {
        await api.register(email.trim(), password);
        registered = true;
      }
      onLoggedIn(await api.login(email.trim(), password));
    } catch (e) {
      if (registered) {
        setMode("login");
        setError("Account created, but automatic sign-in failed. Please log in with your password.");
      } else {
        setError(e instanceof Error ? e.message : "Something went wrong.");
      }
    } finally {
      setBusy(false);
    }
  }

  const title = mode === "login" ? "Log in" : "Register";
  const strength = passwordStrength(password);

  return (
    <div
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className="relative flex min-h-screen flex-col justify-between overflow-hidden px-5 py-6 sm:px-8"
    >
      <CelestialHorizon theme={theme} focused={fieldFocused} mouseX={sx} mouseY={sy} />

      {/* Minimal top bar */}
      <header className="relative z-10 mx-auto flex w-full max-w-5xl items-center justify-between gap-4">
        {onBack ? (
          <button
            type="button"
            onClick={onBack}
            className="flex cursor-pointer items-center gap-2.5 bg-transparent p-0 text-left transition-opacity hover:opacity-80"
            aria-label="Back to home"
          >
            <span className="text-sm text-[var(--text-tertiary)]" aria-hidden>
              ←
            </span>
            <BrandMark />
          </button>
        ) : (
          <BrandMark />
        )}

        {onThemeChange && (
          <ThemeToggle theme={theme} onChange={onThemeChange} layoutGroup="auth-theme-pill" />
        )}
      </header>

      {/* Centered Double-Bezel Auth Card — Pure Sign In / Sign Up only */}
      <main
        className="relative z-10 mx-auto my-auto w-full max-w-[424px] py-10"
        style={{ perspective: "1200px" }}
      >
        <motion.div
          layout
          initial={{ opacity: 0, y: 14, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={QUIET_SPRING}
          style={reduce ? undefined : { rotateX: cardRotateX, rotateY: cardRotateY, transformStyle: "preserve-3d" }}
          className="rounded-[2rem] border border-[var(--border-subtle)] bg-[var(--bg-sidebar)]/85 p-1.5 shadow-[var(--shadow-float)]"
        >
          <motion.div
            layout
            transition={FLUID_SPRING}
            className="relative grid gap-6 overflow-hidden rounded-[1.6rem] border border-[var(--border-strong)] bg-[var(--bg-surface)]/95 p-7 sm:p-9"
          >
            {/* Top copper rim catch */}
            <div
              aria-hidden
              className="pointer-events-none absolute top-0 left-1/2 h-px w-3/4 -translate-x-1/2 bg-gradient-to-r from-transparent via-[var(--accent)] to-transparent opacity-85"
            />
            {!reduce && (
              <motion.div
                aria-hidden
                className="pointer-events-none absolute inset-0 opacity-50"
                style={{ background: topSpotlight }}
              />
            )}

            {/* Floating top 3D-flipping icon tile + clean title */}
            <div className="relative grid justify-items-center gap-3 text-center">
              <ModeBadgeIcon mode={mode} />
              <AnimatePresence mode="wait">
                <motion.h1
                  key={mode}
                  initial={{ opacity: 0, x: mode === "register" ? 10 : -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: mode === "register" ? -10 : 10 }}
                  transition={TACTILE_SPRING}
                  className="text-[1.45rem] font-semibold tracking-[-0.025em]"
                >
                  {mode === "login" ? "Sign in" : "Create an account"}
                </motion.h1>
              </AnimatePresence>
            </div>

            {/* Segmented Login / Register switcher */}
            <div
              role="tablist"
              aria-label="Authentication mode"
              className="relative grid grid-cols-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-1 shadow-[inset_0_1px_2px_rgb(0_0_0/0.16)]"
            >
              {(["login", "register"] as const).map((tab) => {
                const active = mode === tab;
                return (
                  <button
                    key={tab}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    disabled={busy}
                    onClick={() => switchMode(tab)}
                    className={`relative z-0 cursor-pointer rounded-lg py-1.5 text-xs font-semibold transition-colors ${
                      active
                        ? "text-[var(--text-primary)]"
                        : "text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="auth-tab"
                        transition={TACTILE_SPRING}
                        className="absolute inset-0 -z-10 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-xs"
                      />
                    )}
                    {tab === "login" ? "Log in" : "Register"}
                  </button>
                );
              })}
            </div>

            {/* Email & Password fields only */}
            <form
              onSubmit={submit}
              onFocus={() => setFieldFocused(true)}
              onBlur={(e) => {
                if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
                  setFieldFocused(false);
                }
              }}
              aria-label={title}
              noValidate
              className="relative !gap-4"
            >
              <div className="group grid gap-1.5">
                <label htmlFor="auth-email" className="!block">
                  Email
                </label>
                <div className="relative flex items-center">
                  <span className="pointer-events-none absolute left-3.5 flex items-center">
                    <MailIcon />
                  </span>
                  <input
                    id="auth-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    aria-invalid={Boolean(error) || undefined}
                    placeholder="you@university.edu"
                    className="!h-11 !rounded-xl !pl-10 shadow-[inset_0_1px_2px_rgb(0_0_0/0.18)]"
                    onChange={(e) => {
                      setError(null);
                      setEmail(e.target.value);
                    }}
                  />
                </div>
              </div>

              <div className="group grid gap-1.5">
                <label htmlFor="auth-password" className="!block">
                  Password
                </label>
                <div className="relative flex items-center">
                  <span className="pointer-events-none absolute left-3.5 flex items-center">
                    <LockIcon />
                  </span>
                  <input
                    id="auth-password"
                    type={showPassword ? "text" : "password"}
                    required
                    autoComplete={mode === "login" ? "current-password" : "new-password"}
                    value={password}
                    aria-invalid={Boolean(error) || undefined}
                    aria-describedby={mode === "register" ? "password-hint" : undefined}
                    placeholder={mode === "login" ? "Enter your password" : "Create a password (8+ chars)"}
                    className="!h-11 !rounded-xl !pr-11 !pl-10 shadow-[inset_0_1px_2px_rgb(0_0_0/0.18)]"
                    onChange={(e) => {
                      setError(null);
                      setPassword(e.target.value);
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    aria-pressed={showPassword}
                    className="absolute right-2.5 flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg bg-transparent p-0 text-[var(--text-tertiary)] transition-colors hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)]"
                  >
                    <EyeIcon visible={showPassword} />
                  </button>
                </div>

                <AnimatePresence initial={false}>
                  {mode === "register" && (
                    <motion.div
                      key="strength-meter"
                      initial={{ opacity: 0, y: -4 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -4 }}
                      transition={FLUID_SPRING}
                      id="password-hint"
                      className="grid gap-1.5 pt-1"
                    >
                      <div className="grid grid-cols-4 gap-1.5" aria-hidden>
                        {[1, 2, 3, 4].map((seg) => {
                          const filled = strength.score >= seg;
                          const color =
                            strength.score <= 1
                              ? "var(--pivot-text)"
                              : strength.score === 2
                                ? "var(--accent)"
                                : "var(--go-text)";
                          return (
                            <span
                              key={seg}
                              className="h-1 overflow-hidden rounded-full bg-[var(--bg-subtle)]"
                            >
                              <motion.span
                                className="block h-full origin-left rounded-full"
                                style={{ background: color }}
                                animate={{ scaleX: filled ? 1 : 0 }}
                                transition={TACTILE_SPRING}
                              />
                            </span>
                          );
                        })}
                      </div>
                      <span
                        className={`text-xs transition-colors ${
                          strength.score >= 2 ? "text-[var(--go-text)]" : "text-[var(--text-tertiary)]"
                        }`}
                      >
                        {strength.label}
                      </span>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>

              {error && <p role="alert">{error}</p>}

              <motion.button
                type="submit"
                disabled={busy}
                aria-busy={busy}
                whileTap={{ scale: 0.985 }}
                className="btn-primary group/cta relative mt-1 !h-12 w-full overflow-hidden !rounded-xl shadow-[inset_0_1px_0_rgb(255_255_255/0.28),0_10px_24px_-12px_var(--accent)]"
              >
                <span className="relative z-10">
                  {busy
                    ? mode === "login"
                      ? "Signing in..."
                      : "Creating account..."
                    : mode === "login"
                      ? "Sign in"
                      : "Create account"}
                </span>
                {!busy && (
                  <span
                    aria-hidden
                    className="relative z-10 transition-transform duration-150 group-hover/cta:translate-x-0.5"
                  >
                    →
                  </span>
                )}
              </motion.button>
            </form>

            {/* Minimal switch link only */}
            <p className="relative text-center text-xs text-[var(--text-secondary)]">
              {mode === "login" ? "Don't have an account? " : "Already have an account? "}
              <button
                type="button"
                disabled={busy}
                onClick={() => switchMode(mode === "login" ? "register" : "login")}
                className="cursor-pointer bg-transparent p-0 font-semibold text-[var(--text-primary)] underline-offset-4 hover:text-[var(--accent)] hover:underline disabled:opacity-45"
              >
                {mode === "login" ? "Sign up" : "Sign in"}
              </button>
            </p>
          </motion.div>
        </motion.div>
      </main>

      <div aria-hidden className="h-6" />
    </div>
  );
}
