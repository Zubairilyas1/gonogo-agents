import { AnimatePresence, motion, useMotionTemplate, useMotionValue, useReducedMotion, useSpring, useTransform } from "motion/react";
import { type MouseEvent, useState } from "react";
import { BAR_SPRING, drawerVariants, QUIET_SPRING, TACTILE_SPRING } from "../../motion";

type PresetId = "go" | "pivot" | "nogo";

interface SampleDim {
  name: string;
  score: number;
  weight: string;
  source: string;
  sourceName: string;
  quote: string;
}

interface SamplePreset {
  id: PresetId;
  tabLabel: string;
  title: string;
  verdict: "GO" | "PIVOT" | "NO-GO";
  stability: "STABLE" | "BORDERLINE";
  stabilityText: string;
  confidence: number;
  score: number | null;
  gates: { label: string; status: "pass" | "fail" | "not_run"; note?: string }[];
  dimensions: SampleDim[];
  satelliteTitle: string;
  satelliteBody: string;
  satelliteMeta: string;
}

const PRESETS: Record<PresetId, SamplePreset> = {
  go: {
    id: "go",
    tabLabel: "CS Lab Assistant",
    title: "Automated PR feedback assistant for university CS labs",
    verdict: "GO",
    stability: "STABLE",
    stabilityText: "Stable · 14/14 runs",
    confidence: 84,
    score: 78.4,
    gates: [
      { label: "Evidence", status: "pass" },
      { label: "Feasibility", status: "pass" },
      { label: "Risk", status: "pass" },
      { label: "Duplicate", status: "pass" },
    ],
    dimensions: [
      {
        name: "Demand / pain",
        score: 4.3,
        weight: "25%",
        source: "hn#4129",
        sourceName: "Hacker News",
        quote: "TAs spend 60% of lab grading hours leaving the exact same style & edge-case comments on GitHub PRs.",
      },
      {
        name: "Competition",
        score: 3.4,
        weight: "15%",
        source: "yc#w24",
        sourceName: "Y Combinator",
        quote: "Commercial PR bots target enterprise teams; none explain bugs at CS101 level or aggregate TA dashboards.",
      },
      {
        name: "Differentiation",
        score: 3.9,
        weight: "20%",
        source: "gh#8821",
        sourceName: "GitHub",
        quote: "Open-source autograders check test pass/fail only—pedagogical explanations per rubric remain underserved.",
      },
      {
        name: "Feasibility",
        score: 4.2,
        weight: "20%",
        source: "profile",
        sourceName: "Profile Fit",
        quote: "2 developers × 12 hrs/wk × 12 weeks matches GitHub App + LLM rubric MVP on laptop compute.",
      },
      {
        name: "Risk",
        score: 4.0,
        weight: "10%",
        source: "hn#3910",
        sourceName: "Hacker News",
        quote: "Prompt-injection risk mitigated by sandboxing student code and running deterministic rubric checks.",
      },
      {
        name: "Learning value",
        score: 4.5,
        weight: "10%",
        source: "rubric",
        sourceName: "Rubric v2",
        quote: "Covers GitHub webhooks, structured evaluation, and full-stack analytics—strong portfolio artifact.",
      },
    ],
    satelliteTitle: "What-if simulation",
    satelliteBody: "Add rubric export for instructors",
    satelliteMeta: "→ GO at 81.2 (+0.4 differentiation)",
  },
  pivot: {
    id: "pivot",
    tabLabel: "AI Study Planner",
    title: "General AI study planner & flashcard web app for students",
    verdict: "PIVOT",
    stability: "BORDERLINE",
    stabilityText: "Borderline · 11/14 runs",
    confidence: 79,
    score: 61.2,
    gates: [
      { label: "Evidence", status: "pass" },
      { label: "Feasibility", status: "pass" },
      { label: "Risk", status: "pass" },
      { label: "Duplicate", status: "pass" },
    ],
    dimensions: [
      {
        name: "Demand / pain",
        score: 3.8,
        weight: "25%",
        source: "hn#2904",
        sourceName: "Hacker News",
        quote: "Students repeatedly look for lightweight exam pacing tools before finals week.",
      },
      {
        name: "Competition",
        score: 2.2,
        weight: "15%",
        source: "yc#s23",
        sourceName: "Y Combinator",
        quote: "Crowded category: Quizlet, Anki, Notion AI, and 30+ student wrappers already compete head-on.",
      },
      {
        name: "Differentiation",
        score: 2.6,
        weight: "20%",
        source: "gh#5102",
        sourceName: "GitHub",
        quote: "Generic PDF-to-flashcard flow lacks a defensible wedge without syllabus/LMS integration.",
      },
      {
        name: "Feasibility",
        score: 4.1,
        weight: "20%",
        source: "profile",
        sourceName: "Profile Fit",
        quote: "Straightforward web stack easily fits within a single semester timeline.",
      },
      {
        name: "Risk",
        score: 3.7,
        weight: "10%",
        source: "hn#3312",
        sourceName: "Hacker News",
        quote: "Low technical risk; primary risk is zero user retention after first exam.",
      },
      {
        name: "Learning value",
        score: 3.4,
        weight: "10%",
        source: "rubric",
        sourceName: "Rubric v2",
        quote: "Solid CRUD + scheduling scope, though common in student portfolios.",
      },
    ],
    satelliteTitle: "Suggested pivot",
    satelliteBody: "Narrow to CS101 exam error logs",
    satelliteMeta: "→ GO at 74.8 (+1.4 competition)",
  },
  nogo: {
    id: "nogo",
    tabLabel: "Drone Delivery OS",
    title: "Autonomous campus drone fleet with custom vision navigation",
    verdict: "NO-GO",
    stability: "STABLE",
    stabilityText: "Stable · 14/14 runs",
    confidence: 91,
    score: null,
    gates: [
      { label: "Evidence", status: "pass" },
      { label: "Feasibility", status: "fail", note: "340 h needed, 144 h available" },
      { label: "Risk", status: "not_run" },
      { label: "Duplicate", status: "not_run" },
    ],
    dimensions: [
      {
        name: "Demand / pain",
        score: 3.2,
        weight: "25%",
        source: "yc#w22",
        sourceName: "Y Combinator",
        quote: "Campus delivery demand exists, though ground robots dominate due to airspace rules.",
      },
      {
        name: "Competition",
        score: 3.1,
        weight: "15%",
        source: "hn#1842",
        sourceName: "Hacker News",
        quote: "Well-funded robotics incumbents already hold campus permits and fleet hardware.",
      },
      {
        name: "Differentiation",
        score: 3.5,
        weight: "20%",
        source: "gh#7740",
        sourceName: "GitHub",
        quote: "Custom onboard SLAM + vision stack is ambitious but unproven on budget hardware.",
      },
      {
        name: "Feasibility",
        score: 1.1,
        weight: "20%",
        source: "profile",
        sourceName: "Profile Fit",
        quote: "Hard gate tripped: hardware procurement, flight regulation, and GPU training exceed 12-week laptop budget.",
      },
      {
        name: "Risk",
        score: 1.4,
        weight: "10%",
        source: "hn#4008",
        sourceName: "Hacker News",
        quote: "High safety, regulatory, and hardware failure risk for an academic semester.",
      },
      {
        name: "Learning value",
        score: 4.4,
        weight: "10%",
        source: "rubric",
        sourceName: "Rubric v2",
        quote: "High learning ceiling, but unlikely to reach a working demo within constraints.",
      },
    ],
    satelliteTitle: "Hard gate triggered",
    satelliteBody: "Feasibility gate blocked score",
    satelliteMeta: "340 h estimated vs 144 h budget",
  },
};

const PIVOT_APPLIED_OVERRIDES: Record<string, Partial<SampleDim>> = {
  Competition: { score: 3.6 },
  Differentiation: { score: 3.9 },
  "Demand / pain": { score: 4.1 },
};

const SCORE_COLOR = {
  GO: "var(--go-text)",
  PIVOT: "var(--pivot-text)",
  "NO-GO": "var(--nogo-text)",
} as const;

/** Tactile 3D-tilting interactive Hero Verdict Sandbox (pure CSS 3D + Motion, zero Three.js). */
export function VerdictSandbox3D() {
  const reduce = useReducedMotion();
  const [presetId, setPresetId] = useState<PresetId>("go");
  const [pivotApplied, setPivotApplied] = useState(false);
  const [openCitation, setOpenCitation] = useState<string | null>(null);

  // Normalized cursor position (-0.5 to 0.5) for smooth 3D tilt & parallax
  const mx = useMotionValue(0);
  const my = useMotionValue(0);
  const gx = useMotionValue(50);
  const gy = useMotionValue(0);

  const springX = useSpring(mx, { stiffness: 180, damping: 24 });
  const springY = useSpring(my, { stiffness: 180, damping: 24 });

  const rotateX = useTransform(springY, [-0.5, 0.5], [3.5, -3.5]);
  const rotateY = useTransform(springX, [-0.5, 0.5], [-4, 4]);
  const satTopX = useTransform(springX, [-0.5, 0.5], [10, -10]);
  const satTopY = useTransform(springY, [-0.5, 0.5], [8, -8]);
  const satBotX = useTransform(springX, [-0.5, 0.5], [-8, 8]);
  const satBotY = useTransform(springY, [-0.5, 0.5], [-6, 6]);
  const rimSheen = useMotionTemplate`radial-gradient(420px circle at ${gx}% ${gy}%, var(--accent-soft), transparent 70%)`;

  function onMouseMove(e: MouseEvent<HTMLDivElement>) {
    if (reduce) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    mx.set(px - 0.5);
    my.set(py - 0.5);
    gx.set(Math.round(px * 100));
    gy.set(Math.round(py * 100));
  }

  function onMouseLeave() {
    mx.set(0);
    my.set(0);
    gx.set(50);
    gy.set(0);
  }

  const base = PRESETS[presetId];
  const isPivoted = presetId === "pivot" && pivotApplied;
  const activeVerdict = isPivoted ? "GO" : base.verdict;
  const activeScore = isPivoted ? 74.8 : base.score;
  const activeStability = isPivoted ? "STABLE" : base.stability;
  const activeStabilityText = isPivoted ? "Stable · 14/14 runs" : base.stabilityText;
  const activeTitle = isPivoted
    ? "CS101 exam error-log & weakness tracker integrated with course syllabus"
    : base.title;
  const activeDimensions = base.dimensions.map((d) =>
    isPivoted && PIVOT_APPLIED_OVERRIDES[d.name]
      ? { ...d, ...PIVOT_APPLIED_OVERRIDES[d.name] }
      : d,
  );

  const selectedDim = activeDimensions.find((d) => d.source === openCitation) ?? null;

  return (
    <div
      className="relative mx-auto w-full max-w-4xl"
      style={{ perspective: "1200px" }}
      onMouseMove={onMouseMove}
      onMouseLeave={onMouseLeave}
    >
      {/* Interactive Preset Switcher Pill */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div
          role="tablist"
          aria-label="Try live verdict examples"
          className="inline-flex flex-wrap gap-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1"
        >
          {(["go", "pivot", "nogo"] as const).map((id) => {
            const p = PRESETS[id];
            const active = presetId === id;
            return (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => {
                  setPresetId(id);
                  setPivotApplied(false);
                  setOpenCitation(null);
                }}
                className={`relative z-0 flex cursor-pointer items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? "text-[var(--text-primary)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="sandbox-preset"
                    transition={TACTILE_SPRING}
                    className="absolute inset-0 -z-10 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] shadow-xs"
                  />
                )}
                <span>{p.tabLabel}</span>
                <span
                  className="font-mono text-[0.65rem] font-semibold"
                  style={{ color: SCORE_COLOR[p.verdict] }}
                >
                  {p.verdict}
                </span>
              </button>
            );
          })}
        </div>

        <span className="font-mono text-[0.72rem] text-[var(--text-tertiary)]">
          Interactive preview · click any source ID
        </span>
      </div>

      {/* 3D Tilting Stage */}
      <motion.div
        style={reduce ? undefined : { rotateX, rotateY, transformStyle: "preserve-3d" }}
        className="relative"
      >
        {/* Top-Right 3D Parallax Satellite Card */}
        <motion.div
          aria-hidden
          style={reduce ? undefined : { x: satTopX, y: satTopY, rotate: 2 }}
          className="surface-card pointer-events-none absolute -top-5 -right-4 z-20 hidden w-64 gap-1 p-3.5 shadow-[var(--shadow-float)] lg:grid"
        >
          <span className="font-mono text-[0.65rem] tracking-wider text-[var(--accent)] uppercase">
            {isPivoted ? "Pivot applied" : base.satelliteTitle}
          </span>
          <p className="text-xs font-medium text-[var(--text-primary)]">
            {isPivoted ? "Narrowed to CS101 syllabus" : base.satelliteBody}
          </p>
          <span
            className="font-mono text-[0.7rem]"
            style={{ color: activeVerdict === "NO-GO" ? "var(--nogo-text)" : "var(--go-text)" }}
          >
            {isPivoted ? "Verdict flipped: PIVOT → GO" : base.satelliteMeta}
          </span>
        </motion.div>

        {/* Main Verdict Dossier Surface wrapped in Sculpted Double-Bezel Hardware Frame */}
        <div className="rounded-[1.9rem] border border-[var(--border-subtle)] bg-[var(--bg-sidebar)]/80 p-1.5 shadow-[var(--shadow-float)]">
        <div
          aria-label="Sample verdict dossier"
          className="relative grid gap-6 overflow-hidden rounded-[1.5rem] border border-[var(--border-strong)] bg-[var(--bg-surface)]/95 p-6 sm:p-8"
        >
          {/* Machined top-center Burnt Copper 1px specular rim */}
          <div
            aria-hidden
            className="pointer-events-none absolute top-0 left-1/2 h-px w-3/4 -translate-x-1/2 bg-gradient-to-r from-transparent via-[var(--accent)] to-transparent opacity-85"
          />
          {/* Subtle hardware specular edge sheen */}
          {!reduce && (
            <motion.div
              aria-hidden
              className="pointer-events-none absolute inset-0 opacity-55"
              style={{ background: rimSheen }}
            />
          )}

          {/* Header */}
          <div className="relative flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border-subtle)] pb-5">
            <div className="grid gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <motion.span
                  key={activeVerdict}
                  initial={{ scale: 0.92, opacity: 0.6 }}
                  animate={{ scale: 1, opacity: 1 }}
                  transition={TACTILE_SPRING}
                  className="badge"
                  data-verdict={activeVerdict}
                >
                  {activeVerdict}
                </motion.span>
                <span className="badge" data-stability={activeStability}>
                  {activeStabilityText}
                </span>
                <span className="font-mono text-xs text-[var(--text-tertiary)]">
                  Confidence {base.confidence}%
                </span>
              </div>
              <h2 className="text-lg sm:text-xl">{activeTitle}</h2>
            </div>

            <div className="text-left sm:text-right">
              <motion.span
                key={String(activeScore)}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={QUIET_SPRING}
                className="block font-mono text-3xl font-semibold tracking-tight tabular-nums"
                style={{ color: SCORE_COLOR[activeVerdict] }}
              >
                {activeScore === null ? "—" : activeScore.toFixed(1)}
              </motion.span>
              <span className="font-mono text-[0.68rem] tracking-widest text-[var(--text-tertiary)] uppercase">
                {activeScore === null ? "Gate failed" : "of 100 · GO ≥ 70"}
              </span>
            </div>
          </div>

          {/* Live What-If Toggle Banner (when on PIVOT example) */}
          <AnimatePresence>
            {presetId === "pivot" && (
              <motion.div
                key="whatif-sandbox-bar"
                variants={drawerVariants}
                initial="initial"
                animate="animate"
                exit="exit"
                className="relative flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-subtle)] px-4 py-3"
              >
                <div className="grid gap-0.5 text-xs">
                  <span className="font-semibold text-[var(--text-primary)]">
                    Live What-If Simulator
                  </span>
                  <span className="text-[var(--text-secondary)]">
                    Test narrowing scope to CS101 exam error logs and watch M11 recompute the verdict.
                  </span>
                </div>
                <motion.button
                  type="button"
                  whileTap={{ scale: 0.98 }}
                  onClick={() => setPivotApplied((v) => !v)}
                  className={pivotApplied ? "btn-secondary !px-3.5 !py-1.5 !text-xs" : "btn-primary !px-3.5 !py-1.5 !text-xs"}
                >
                  {pivotApplied ? "Reset to v1 (PIVOT)" : "Apply scope pivot →"}
                </motion.button>
              </motion.div>
            )}
          </AnimatePresence>

          {/* Gates Strip */}
          <div className="relative flex flex-wrap items-center gap-2">
            {base.gates.map((g) => (
              <span key={g.label} className="gate-chip" data-status={g.status}>
                {g.label}: {g.status === "pass" ? "passed" : g.status === "fail" ? "FAILED" : "not run"}
                {g.note ? ` (${g.note})` : ""}
              </span>
            ))}
          </div>

          {/* 6-Dimension Matrix with Clickable Evidence Citations */}
          <div className="relative grid gap-3 sm:grid-cols-2">
            {activeDimensions.map((dim) => {
              const isSelected = openCitation === dim.source;
              return (
                <div
                  key={dim.name}
                  className={`surface-inset grid gap-2 px-4 py-3 transition-colors ${
                    isSelected ? "border-[var(--accent)]" : ""
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-medium text-[var(--text-primary)]">{dim.name}</span>
                    <div className="flex items-center gap-2 font-mono tabular-nums">
                      <span className="text-[var(--text-tertiary)]">{dim.weight}</span>
                      <span className="font-semibold text-[var(--text-primary)]">
                        {dim.score.toFixed(1)}/5
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center justify-between gap-3">
                    <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-[var(--bg-surface)]">
                      <motion.span
                        className="block h-full origin-left rounded-full"
                        style={{
                          background:
                            dim.score < 2.5 ? "var(--nogo-text)" : "var(--accent)",
                        }}
                        animate={{ scaleX: Math.max(0.05, dim.score / 5) }}
                        transition={BAR_SPRING}
                      />
                    </span>
                    <button
                      type="button"
                      aria-expanded={isSelected}
                      onClick={() => setOpenCitation(isSelected ? null : dim.source)}
                      className={`cursor-pointer rounded border px-1.5 py-0.5 font-mono text-[0.68rem] transition-colors ${
                        isSelected
                          ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--text-primary)]"
                          : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      {dim.source}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Evidence Citation Drawer */}
          <AnimatePresence>
            {selectedDim && (
              <motion.div
                key={selectedDim.source}
                variants={drawerVariants}
                initial="initial"
                animate="animate"
                exit="exit"
                className="relative flex flex-wrap items-start justify-between gap-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-4 py-3 text-xs"
              >
                <div className="grid gap-1">
                  <div className="flex items-center gap-2 font-mono">
                    <span className="text-[var(--accent)]">{selectedDim.source}</span>
                    <span className="text-[var(--text-tertiary)]">· {selectedDim.sourceName}</span>
                    <span className="text-[var(--text-tertiary)]">· {selectedDim.name}</span>
                  </div>
                  <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                    “{selectedDim.quote}”
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setOpenCitation(null)}
                  className="btn-ghost !px-2 !py-1 !text-xs"
                >
                  Close
                </button>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
        </div>

        {/* Bottom-Left 3D Parallax Satellite Pill */}
        <motion.div
          aria-hidden
          style={reduce ? undefined : { x: satBotX, y: satBotY, rotate: -1.5 }}
          className="surface-card pointer-events-none absolute -bottom-4 -left-4 z-20 hidden items-center gap-2.5 px-4 py-2.5 shadow-[var(--shadow-float)] lg:inline-flex"
        >
          <span
            className="h-2 w-2 rounded-full"
            style={{ background: SCORE_COLOR[activeVerdict] }}
          />
          <span className="font-mono text-xs text-[var(--text-secondary)]">
            engine m11@v1 · deterministic rules
          </span>
        </motion.div>
      </motion.div>
    </div>
  );
}
