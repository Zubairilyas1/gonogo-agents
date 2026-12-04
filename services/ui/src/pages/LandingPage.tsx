import {
  AnimatePresence,
  motion,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
} from "motion/react";
import { type FormEvent, useRef, useState } from "react";
import { BrandMark } from "../App";
import { AgentFlowDiagram } from "../components/landing/AgentFlowDiagram";
import { VerdictSandbox3D } from "../components/landing/VerdictSandbox3D";
import { VersionMorphCard } from "../components/landing/VersionMorphCard";
import { CountUp, Reveal } from "../components/Motion";
import { drawerVariants, QUIET_SPRING, staggerItemVariants, staggerListVariants } from "../motion";
import { type Theme, ThemeToggle } from "../theme";

const METRICS = [
  { idx: "01", to: 2044, suffix: "+", label: "Indexed cards from Hacker News, GitHub & YC" },
  { idx: "02", to: 6, suffix: "", label: "Weighted rubric dimensions scored per idea" },
  { idx: "03", to: 14, suffix: "×", label: "Perturbation runs testing verdict stability" },
  { idx: "04", to: 0, suffix: "", label: "Verdicts decided by an LLM (100% deterministic)" },
];

const EASE_OUT = [0.22, 1, 0.36, 1] as const;

/** Hero headline: words rise in one by one; the accent word gets a drawn underline. */
function HeroHeadline() {
  const reduce = useReducedMotion();
  const words = ["Decide", "what", "to", "build", "with"];
  return (
    <h1
      className="font-[var(--font-display)] font-extrabold tracking-[-0.038em] text-[var(--text-primary)]"
      style={{ fontSize: "clamp(2.85rem, 6.6vw, 5.4rem)", lineHeight: 0.96 }}
    >
      {words.map((w, i) => (
        <motion.span
          key={w}
          className="inline-block"
          initial={reduce ? false : { opacity: 0, y: "0.42em" }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.65, delay: 0.05 + i * 0.065, ease: EASE_OUT }}
        >
          {w}&nbsp;
        </motion.span>
      ))}
      <motion.span
        className="relative inline-block text-[var(--accent)]"
        initial={reduce ? false : { opacity: 0, y: "0.42em" }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.75, delay: 0.42, ease: EASE_OUT }}
      >
        certainty.
        <svg
          aria-hidden
          viewBox="0 0 300 20"
          preserveAspectRatio="none"
          className="absolute -bottom-[0.12em] left-0 h-[0.16em] w-[92%]"
        >
          <motion.path
            d="M2 14 C 80 4, 200 4, 298 12"
            fill="none"
            stroke="currentColor"
            strokeWidth="5"
            strokeLinecap="round"
            initial={{ pathLength: reduce ? 1 : 0 }}
            animate={{ pathLength: 1 }}
            transition={{ duration: 0.85, delay: 0.95, ease: EASE_OUT }}
          />
        </svg>
      </motion.span>
    </h1>
  );
}

/** Photorealistic Apple-keynote hero panorama with scroll-linked parallax & seamless bottom canvas melt. */
function HeroPanorama({ theme }: { theme: Theme }) {
  const reduce = useReducedMotion();
  const isDark = theme === "dark";
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ["start start", "end start"],
  });
  const y = useTransform(scrollYProgress, [0, 1], [0, 96]);
  const scale = useTransform(scrollYProgress, [0, 1], [1.01, 1.08]);

  return (
    <div
      ref={ref}
      aria-hidden
      className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[1080px] max-h-[112%] overflow-hidden"
    >
      <motion.div
        style={reduce ? undefined : { y, scale }}
        className="absolute inset-[-16px]"
      >
        {/* Dark Mode: Photorealistic Obsidian Starry Alpine Twilight */}
        <motion.img
          src="/landing-hero-dark.jpg"
          alt=""
          decoding="async"
          initial={false}
          animate={{ opacity: isDark ? 1 : 0 }}
          transition={{ duration: 0.75, ease: EASE_OUT }}
          className="absolute inset-0 h-full w-full object-cover object-bottom select-none"
        />
        {/* Light Mode: Photorealistic Golden Alpine Dawn */}
        <motion.img
          src="/landing-hero-light.jpg"
          alt=""
          decoding="async"
          initial={false}
          animate={{ opacity: isDark ? 0 : 1 }}
          transition={{ duration: 0.75, ease: EASE_OUT }}
          className="absolute inset-0 h-full w-full object-cover object-bottom select-none"
        />
      </motion.div>

      {/* Delicate Shooting Star over Dark Hero Sky */}
      {isDark && !reduce && (
        <svg
          viewBox="0 0 1440 700"
          preserveAspectRatio="xMidYMin slice"
          className="absolute inset-x-0 top-0 h-[55%] w-full"
          fill="none"
        >
          <defs>
            <linearGradient id="hero-star-grad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0" />
              <stop offset="70%" stopColor="#ffe5c4" stopOpacity="0.65" />
              <stop offset="100%" stopColor="#ffffff" stopOpacity="0.95" />
            </linearGradient>
          </defs>
          <motion.line
            x1="0"
            y1="0"
            x2="115"
            y2="38"
            stroke="url(#hero-star-grad)"
            strokeWidth="1.4"
            strokeLinecap="round"
            initial={{ x: 220, y: 76, opacity: 0 }}
            animate={{ x: [220, 620], y: [76, 210], opacity: [0, 0.9, 0] }}
            transition={{ duration: 1.1, repeat: Infinity, repeatDelay: 10, ease: "easeOut" }}
          />
        </svg>
      )}

      {/* Subtle top-scrim for razor-sharp headline legibility */}
      <div
        className="absolute inset-0 transition-opacity duration-700"
        style={{
          background: isDark
            ? "linear-gradient(180deg, rgb(6 7 11 / 0.42) 0%, rgb(6 7 11 / 0.16) 44%, rgb(11 12 14 / 0.68) 80%, var(--bg-canvas) 100%)"
            : "linear-gradient(180deg, rgb(245 244 240 / 0.32) 0%, rgb(245 244 240 / 0.08) 45%, rgb(245 244 240 / 0.72) 82%, var(--bg-canvas) 100%)",
        }}
      />
    </div>
  );
}

const FAQS = [
  {
    q: "Does an LLM decide GO or NO-GO?",
    a: "Never. Language models gather evidence and produce rubric-grounded dimension scores with source citations. A deterministic, unit-tested Verdict Engine (M11) applies all four gates, weighted thresholds, and stability checks.",
  },
  {
    q: "Where does the market evidence come from?",
    a: "From a hybrid RAG knowledge base (pgvector + full-text RRF + cross-encoder reranking) built from Hacker News discussions, GitHub repositories, and Y Combinator companies. Every citation resolves back to its original URL.",
  },
  {
    q: "How does my student profile change the verdict?",
    a: "Your skills, weekly hours, available weeks, team size, compute tier, and goal directly shape feasibility scoring and weightings. A great 6-month startup idea might score PIVOT for a solo 12-week course project.",
  },
  {
    q: "What if I disagree with one of the scores?",
    a: "Every scored dimension has an inline Challenge action. Submit your counter-claim and the Skeptic and Critic re-evaluate that dimension against evidence. You can also test scope changes with What-If to create a new version.",
  },
  {
    q: "How is my session and data handled?",
    a: "Authentication tokens stay strictly in browser sessionStorage and clear when the tab closes. Your profile, ideas, and version history are stored only to compute and compare your verdicts.",
  },
];

interface Props {
  theme: Theme;
  onThemeChange: (next: Theme) => void;
  onNavigateAuth: (mode: "login" | "register", prefillEmail?: string) => void;
  onOpenLegal: (doc: "terms" | "privacy") => void;
}

export function LandingPage({ theme, onThemeChange, onNavigateAuth, onOpenLegal }: Props) {
  const [quickEmail, setQuickEmail] = useState("");
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  const { scrollYProgress } = useScroll();
  const scrollScale = useSpring(scrollYProgress, { stiffness: 280, damping: 32, restDelta: 0.001 });
  const isDark = theme === "dark";

  function submitQuickStart(event: FormEvent) {
    event.preventDefault();
    onNavigateAuth("register", quickEmail.trim());
  }

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Sleek Sticky Navbar + 2px Copper Reading Progress Hairline */}
      <header className="sticky top-0 z-30 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)]/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
          <a href="#top" className="hover:no-underline">
            <BrandMark />
          </a>

          <nav
            aria-label="Landing sections"
            className="hidden items-center gap-7 text-sm text-[var(--text-secondary)] md:flex"
          >
            <a
              href="#how-it-works"
              className="text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] hover:no-underline"
            >
              How it works
            </a>
            <a
              href="#verdict-engine"
              className="text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] hover:no-underline"
            >
              Verdict engine
            </a>
            <a
              href="#faq"
              className="text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] hover:no-underline"
            >
              FAQ
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            <div className="hidden sm:block">
              <ThemeToggle theme={theme} onChange={onThemeChange} layoutGroup="landing-theme-pill" />
            </div>
            <button
              type="button"
              className="btn-ghost !px-3 !py-1.5"
              onClick={() => onNavigateAuth("login")}
            >
              Log in
            </button>
            <motion.button
              type="button"
              whileTap={{ scale: 0.985 }}
              className="btn-primary !px-4 !py-1.5 shadow-[inset_0_1px_0_rgb(255_255_255/0.25)]"
              onClick={() => onNavigateAuth("register")}
            >
              Get started
            </motion.button>
          </div>
        </div>
        <motion.div
          aria-hidden
          style={{ scaleX: scrollScale }}
          className="h-[2px] w-full origin-left bg-[var(--accent)]"
        />
      </header>

      <main id="top">
        {/* 1. Cinematic Photorealistic Hero Stage */}
        <section className="relative isolate overflow-x-clip">
          <HeroPanorama theme={theme} />

          <div className="mx-auto grid w-full max-w-6xl gap-14 px-5 pt-16 pb-20 sm:px-8 sm:pt-24 sm:pb-28">
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={QUIET_SPRING}
              className="mx-auto grid max-w-3xl justify-items-center gap-6 text-center"
            >
              <span className="inline-flex items-center gap-2 rounded-full border border-[var(--border-strong)] bg-[var(--bg-surface)]/85 px-3.5 py-1 font-mono text-[0.72rem] font-medium tracking-wider text-[var(--text-secondary)] uppercase shadow-xs">
                <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" aria-hidden />
                Multi-agent research · Deterministic verdict
              </span>

              <HeroHeadline />

              <p className="max-w-xl text-base leading-relaxed text-[var(--text-secondary)] sm:text-lg">
                GoNoGo pairs multi-agent market evidence from Hacker News, GitHub, and Y Combinator
                with a deterministic engine calibrated to your skills, hours, and goals.
              </p>

              <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
                <motion.button
                  type="button"
                  whileTap={{ scale: 0.985 }}
                  className="btn-primary group/hero !rounded-full !px-7 !py-3 !text-sm shadow-[inset_0_1px_0_rgb(255_255_255/0.28),0_14px_32px_-12px_var(--accent)]"
                  onClick={() => onNavigateAuth("register")}
                >
                  <span>Start validating free</span>
                  <span
                    aria-hidden
                    className="transition-transform duration-150 group-hover/hero:translate-x-0.5"
                  >
                    →
                  </span>
                </motion.button>
                <button
                  type="button"
                  className="btn-secondary !rounded-full !border-[var(--border-strong)] !bg-[var(--bg-surface)]/85 !px-6 !py-3 !text-sm"
                  onClick={() => onNavigateAuth("login")}
                >
                  Log in to workspace
                </button>
              </div>
            </motion.div>

            {/* Interactive 3D Double-Bezel Verdict Sandbox */}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ ...QUIET_SPRING, delay: 0.1 }}
            >
              <VerdictSandbox3D />
            </motion.div>
          </div>
        </section>

        {/* 2. Sculpted 4-Column Architectural Metrics Band */}
        <section
          aria-label="System metrics"
          className="relative border-y border-[var(--border-subtle)] bg-[var(--bg-sidebar)]"
        >
          <div
            aria-hidden
            className="pointer-events-none absolute top-0 left-1/2 h-px w-1/2 -translate-x-1/2 bg-gradient-to-r from-transparent via-[var(--accent)] to-transparent opacity-60"
          />
          <motion.div
            variants={staggerListVariants}
            initial="initial"
            whileInView="animate"
            viewport={{ once: true, amount: 0.3 }}
            className="mx-auto grid w-full max-w-6xl divide-y divide-[var(--border-subtle)] px-5 sm:grid-cols-2 sm:divide-y-0 sm:px-8 lg:grid-cols-4 lg:divide-x"
          >
            {METRICS.map((m) => (
              <motion.div
                key={m.label}
                variants={staggerItemVariants}
                className="grid gap-2 py-8 sm:px-6 first:sm:pl-0 last:lg:pr-0"
              >
                <span className="font-mono text-[0.68rem] tracking-widest text-[var(--accent)]">
                  {m.idx}
                </span>
                <CountUp
                  to={m.to}
                  suffix={m.suffix}
                  className="font-mono text-3xl font-semibold tracking-tight text-[var(--text-primary)] tabular-nums sm:text-[2.15rem]"
                />
                <p className="text-sm leading-snug text-[var(--text-secondary)]">{m.label}</p>
              </motion.div>
            ))}
          </motion.div>
        </section>

        {/* 3. Benefits & Features — Asymmetric Double-Bezel Interactive Rows */}
        <section
          id="how-it-works"
          className="mx-auto grid w-full max-w-6xl gap-24 px-5 py-24 sm:px-8 sm:py-32"
        >
          {/* Row A: Discover + Validate + Interactive Multi-Agent Flow */}
          <div className="grid items-center gap-10 lg:grid-cols-[0.92fr_1.12fr] lg:gap-16">
            <Reveal className="grid gap-4">
              <p className="eyebrow">01 / Two focused workflows</p>
              <h2 className="text-2xl sm:text-[2rem] sm:leading-[1.15]">
                Discover gaps that fit your profile, or stress-test your own idea.
              </h2>
              <p className="text-sm leading-relaxed text-[var(--text-secondary)] sm:text-base">
                Start in <strong>Discover</strong> to surface ranked project ideas matched to your
                stack, weekly hours, and compute budget. Or jump straight into{" "}
                <strong>Validate</strong> to get a full GO / PIVOT / NO-GO dossier with clarifying
                questions and live tool citations.
              </p>
              <ul className="m-0 grid list-none gap-2.5 p-0 pt-2 text-sm text-[var(--text-secondary)]">
                <li className="flex items-start gap-2.5">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--accent)]" />
                  Live SSE progress stream with transparent spend tracking and human approval gates
                </li>
                <li className="flex items-start gap-2.5">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--accent)]" />
                  Every score links directly to verified source quotes from Hacker News, GitHub, and YC
                </li>
              </ul>
            </Reveal>

            <Reveal delay={0.1}>
              <AgentFlowDiagram />
            </Reveal>
          </div>

          {/* Row B: Deterministic Engine, Challenge & Interactive v1 ↔ v2 Morph */}
          <div
            id="verdict-engine"
            className="grid items-center gap-10 lg:grid-cols-[1.12fr_0.92fr] lg:gap-16"
          >
            <Reveal className="order-2 lg:order-1">
              <VersionMorphCard />
            </Reveal>

            <Reveal delay={0.1} className="order-1 grid gap-4 lg:order-2">
              <p className="eyebrow">02 / Auditable decisions</p>
              <h2 className="text-2xl sm:text-[2rem] sm:leading-[1.15]">
                Challenge weak claims. Simulate pivots before committing.
              </h2>
              <p className="text-sm leading-relaxed text-[var(--text-secondary)] sm:text-base">
                Every verdict shows exactly why it passed or failed, which dimension is weakest,
                and what specific scope change would flip a PIVOT into a GO. Apply a What-If
                suggestion or dispute any dimension to generate a new version and compare both
                side by side.
              </p>
            </Reveal>
          </div>
        </section>

        {/* 4. Cinematic Panoramic Finale CTA Window (Bridges directly into Auth) */}
        <section className="mx-auto w-full max-w-5xl px-5 pb-24 sm:px-8 sm:pb-28">
          <Reveal className="rounded-[2.1rem] border border-[var(--border-subtle)] bg-[var(--bg-sidebar)] p-1.5 shadow-[var(--shadow-float)]">
            <div className="relative grid gap-7 overflow-hidden rounded-[1.7rem] border border-[var(--border-strong)] px-6 py-12 text-center sm:px-12 sm:py-16">
              {/* Photorealistic Panoramic Twilight / Dawn Window */}
              <img
                src={isDark ? "/auth-night.jpg" : "/auth-dawn.jpg"}
                alt=""
                aria-hidden
                decoding="async"
                className="pointer-events-none absolute inset-0 h-full w-full object-cover object-center select-none"
              />
              <div
                aria-hidden
                className="pointer-events-none absolute inset-0"
                style={{
                  background: isDark
                    ? "linear-gradient(180deg, rgb(5 6 10 / 0.72) 0%, rgb(5 6 10 / 0.52) 55%, rgb(5 6 10 / 0.8) 100%)"
                    : "linear-gradient(180deg, rgb(248 247 243 / 0.78) 0%, rgb(248 247 243 / 0.58) 55%, rgb(248 247 243 / 0.82) 100%)",
                }}
              />
              {/* Top specular copper rim */}
              <div
                aria-hidden
                className="pointer-events-none absolute top-0 left-1/2 h-px w-2/3 -translate-x-1/2 bg-gradient-to-r from-transparent via-[var(--accent)] to-transparent opacity-90"
              />

              <div className="relative z-10 mx-auto grid max-w-xl gap-2.5">
                <p className="eyebrow">Get started in 10 seconds</p>
                <h2 className="text-2xl font-bold tracking-tight sm:text-4xl">
                  Run your first idea check today
                </h2>
                <p className="text-sm text-[var(--text-secondary)] sm:text-base">
                  Enter your student email to jump straight into account creation with zero setup friction.
                </p>
              </div>

              <form
                onSubmit={submitQuickStart}
                aria-label="Quick start registration"
                className="relative z-10 mx-auto grid w-full max-w-md gap-2.5 sm:grid-cols-[1fr_auto]"
              >
                <input
                  type="email"
                  aria-label="Email address"
                  value={quickEmail}
                  placeholder="you@university.edu"
                  className="!h-12 !rounded-xl !border-[var(--border-strong)] !bg-[var(--bg-surface)]/92"
                  onChange={(e) => setQuickEmail(e.target.value)}
                />
                <motion.button
                  type="submit"
                  whileTap={{ scale: 0.985 }}
                  className="btn-primary !h-12 !rounded-xl !px-6 whitespace-nowrap shadow-[inset_0_1px_0_rgb(255_255_255/0.28)]"
                >
                  Continue →
                </motion.button>
              </form>
            </div>
          </Reveal>
        </section>

        {/* 5. FAQ Accordion */}
        <section id="faq" className="mx-auto grid w-full max-w-3xl gap-6 px-5 pb-24 sm:px-8">
          <Reveal className="grid gap-1.5 text-center">
            <p className="eyebrow">03 / Questions</p>
            <h2 className="text-2xl sm:text-3xl">Frequently asked</h2>
          </Reveal>

          <Reveal delay={0.08} className="rounded-[1.4rem] border border-[var(--border-subtle)] bg-[var(--bg-sidebar)] p-1.5 shadow-[var(--shadow-card)]">
            <div className="divide-y divide-[var(--border-subtle)] overflow-hidden rounded-[1.1rem] border border-[var(--border-strong)] bg-[var(--bg-surface)]">
              {FAQS.map((item, idx) => {
                const isOpen = openFaq === idx;
                return (
                  <div key={item.q}>
                    <button
                      type="button"
                      aria-expanded={isOpen}
                      onClick={() => setOpenFaq(isOpen ? null : idx)}
                      className="flex w-full cursor-pointer items-center justify-between gap-4 bg-transparent px-6 py-4 text-left text-sm font-semibold text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                    >
                      <span>{item.q}</span>
                      <motion.span
                        aria-hidden
                        animate={{ rotate: isOpen ? 45 : 0 }}
                        transition={{ type: "spring", stiffness: 400, damping: 28 }}
                        className={`font-mono text-lg leading-none transition-colors duration-200 ${
                          isOpen ? "text-[var(--accent)]" : "text-[var(--text-tertiary)]"
                        }`}
                      >
                        +
                      </motion.span>
                    </button>
                    <AnimatePresence initial={false}>
                      {isOpen && (
                        <motion.div
                          variants={drawerVariants}
                          initial="initial"
                          animate="animate"
                          exit="exit"
                          className="px-6 pb-5 text-sm leading-relaxed text-[var(--text-secondary)]"
                        >
                          {item.a}
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                );
              })}
            </div>
          </Reveal>
        </section>
      </main>

      {/* 6. Minimal Legal Footer */}
      <footer className="border-t border-[var(--border-subtle)] bg-[var(--bg-sidebar)]">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-6 text-xs text-[var(--text-tertiary)] sm:px-8">
          <div className="flex flex-wrap items-center gap-4">
            <span className="font-medium text-[var(--text-secondary)]">
              GoNoGo · FAST NUCES CS4032
            </span>
            <button
              type="button"
              onClick={() => onOpenLegal("terms")}
              className="cursor-pointer bg-transparent p-0 text-xs text-[var(--text-tertiary)] underline-offset-4 hover:text-[var(--text-primary)] hover:underline"
            >
              Terms of Service
            </button>
            <button
              type="button"
              onClick={() => onOpenLegal("privacy")}
              className="cursor-pointer bg-transparent p-0 text-xs text-[var(--text-tertiary)] underline-offset-4 hover:text-[var(--text-primary)] hover:underline"
            >
              Privacy Policy
            </button>
          </div>

          <div className="flex items-center gap-4">
            <div className="sm:hidden">
              <ThemeToggle theme={theme} onChange={onThemeChange} layoutGroup="landing-theme-mobile" />
            </div>
            <button
              type="button"
              onClick={() => onNavigateAuth("login")}
              className="cursor-pointer bg-transparent p-0 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              Log in
            </button>
            <button
              type="button"
              onClick={() => onNavigateAuth("register")}
              className="cursor-pointer bg-transparent p-0 text-xs font-medium text-[var(--accent)] hover:underline"
            >
              Create account
            </button>
          </div>
        </div>
      </footer>
    </div>
  );
}
