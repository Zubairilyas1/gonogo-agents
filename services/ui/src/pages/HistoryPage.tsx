import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import type { CompareOut, HistoryApi, IdeaSummary, Side, VerdictLabel, VersionOut } from "../api";
import { dockVariants, drawerVariants, QUIET_SPRING, staggerItemVariants, staggerListVariants } from "../motion";

const DIMENSION_LABEL: Record<string, string> = {
  demand_pain: "Demand / pain",
  competition: "Competition",
  differentiation: "Differentiation",
  feasibility: "Feasibility",
  risk: "Risk",
  learning: "Learning value",
};

const FILTERS: { id: "ALL" | VerdictLabel; label: string }[] = [
  { id: "ALL", label: "All" },
  { id: "GO", label: "GO" },
  { id: "PIVOT", label: "PIVOT" },
  { id: "NO-GO", label: "NO-GO" },
  { id: "INSUFFICIENT_EVIDENCE", label: "Insufficient" },
];

const fmt = (x: number | null) => (x === null ? "abstained" : x.toFixed(1));
const key = (s: Side) => `${s.ideaId}@${s.version}`;

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function IdeasSkeleton() {
  return (
    <div aria-label="Loading ideas" className="bezel-shell">
      <div className="bezel-inner grid divide-y divide-[var(--border-subtle)] overflow-hidden">
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex items-center justify-between gap-4 px-5 py-4">
            <div className="flex items-center gap-3">
              <div className="skeleton h-5 w-44" />
              <div className="skeleton h-5 w-20 rounded-full" />
            </div>
            <div className="skeleton h-4 w-20" />
          </div>
        ))}
      </div>
    </div>
  );
}

/** U9: every idea and version with its verdict; pick two to compare on six dimensions. */
export function HistoryPage({ history }: { history: HistoryApi }) {
  const [ideas, setIdeas] = useState<IdeaSummary[]>([]);
  const [loadingIdeas, setLoadingIdeas] = useState(true);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"ALL" | VerdictLabel>("ALL");
  const [open, setOpen] = useState<string | null>(null);
  const [versions, setVersions] = useState<VersionOut[]>([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [picked, setPicked] = useState<(Side & { title: string })[]>([]);
  const [comparing, setComparing] = useState(false);
  const [comparison, setComparison] = useState<CompareOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoadingIdeas(true);
    history.listIdeas().then(
      (page) => {
        if (!active) return;
        setIdeas(page.items);
        setLoadingIdeas(false);
      },
      (e: Error) => {
        if (!active) return;
        setError(e.message);
        setLoadingIdeas(false);
      },
    );
    return () => {
      active = false;
    };
  }, [history]);

  const counts = useMemo(() => {
    let go = 0;
    let pivot = 0;
    let nogo = 0;
    for (const idea of ideas) {
      if (idea.verdict?.verdict === "GO") go += 1;
      else if (idea.verdict?.verdict === "PIVOT") pivot += 1;
      else if (idea.verdict?.verdict === "NO-GO") nogo += 1;
    }
    return { total: ideas.length, go, pivot, nogo };
  }, [ideas]);

  const filteredIdeas = useMemo(() => {
    const q = query.trim().toLowerCase();
    return ideas.filter((idea) => {
      const matchesQuery = !q || idea.title.toLowerCase().includes(q);
      const matchesFilter = filter === "ALL" || idea.verdict?.verdict === filter;
      return matchesQuery && matchesFilter;
    });
  }, [ideas, query, filter]);

  async function show(ideaId: string) {
    if (open === ideaId) {
      setOpen(null);
      return;
    }
    setOpen(ideaId);
    setVersions([]);
    setLoadingVersions(true);
    setError(null);
    try {
      setVersions(await history.versions(ideaId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load versions.");
    } finally {
      setLoadingVersions(false);
    }
  }

  /** Keep the two most recent picks; picking one again removes it. */
  function toggle(side: Side & { title: string }) {
    setComparison(null);
    setPicked((now) =>
      now.some((p) => key(p) === key(side))
        ? now.filter((p) => key(p) !== key(side))
        : [...now, side].slice(-2),
    );
  }

  function removePick(target: Side) {
    setComparison(null);
    setPicked((now) => now.filter((p) => key(p) !== key(target)));
  }

  async function compare() {
    if (picked.length !== 2) return;
    setError(null);
    setComparing(true);
    try {
      setComparison(await history.compare(picked[0], picked[1]));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not compare.");
    } finally {
      setComparing(false);
    }
  }

  const title = ideas.find((i) => i.id === open)?.title ?? "";

  return (
    <section aria-label="History" className="grid gap-7">
      {/* Compact Portfolio KPI Strip (when ideas exist) */}
      {!loadingIdeas && ideas.length > 0 && (
        <div className="bezel-shell">
          <div className="bezel-inner grid grid-cols-2 divide-y divide-[var(--border-subtle)] sm:grid-cols-4 sm:divide-x sm:divide-y-0">
            {[
              { label: "Total ideas", value: counts.total, color: "var(--text-primary)" },
              { label: "GO verdicts", value: counts.go, color: "var(--go-text)" },
              { label: "PIVOT verdicts", value: counts.pivot, color: "var(--pivot-text)" },
              { label: "NO-GO verdicts", value: counts.nogo, color: "var(--nogo-text)" },
            ].map((stat) => (
              <div key={stat.label} className="grid gap-1 px-5 py-4">
                <span className="font-mono text-[0.68rem] tracking-wider text-[var(--text-tertiary)] uppercase">
                  {stat.label}
                </span>
                <span
                  className="font-mono text-2xl font-semibold tabular-nums"
                  style={{ color: stat.color }}
                >
                  {stat.value}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Search & Verdict Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-baseline gap-2.5">
          <h2>Your ideas</h2>
          {!loadingIdeas && (
            <span className="font-mono text-xs text-[var(--text-tertiary)] tabular-nums">
              {filteredIdeas.length} of {ideas.length}
            </span>
          )}
        </div>

        {ideas.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="search"
              aria-label="Filter ideas by title"
              value={query}
              placeholder="Search ideas..."
              onChange={(e) => setQuery(e.target.value)}
              className="!h-9 !w-48 !rounded-lg !py-1.5 !text-xs shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
            />
            <div role="group" aria-label="Filter by verdict" className="flex flex-wrap gap-1">
              {FILTERS.map((f) => {
                const active = filter === f.id;
                return (
                  <button
                    key={f.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setFilter(f.id)}
                    className={`cursor-pointer rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                      active
                        ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--text-primary)]"
                        : "border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {f.label}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {error && <p role="alert">{error}</p>}

      {loadingIdeas ? (
        <IdeasSkeleton />
      ) : ideas.length === 0 && !error ? (
        <div className="bezel-shell">
          <div className="bezel-inner p-7 text-sm text-[var(--text-secondary)]">
            No ideas yet: validate or discover one.
          </div>
        </div>
      ) : filteredIdeas.length === 0 ? (
        <div className="bezel-shell">
          <div className="bezel-inner flex items-center justify-between p-6 text-sm text-[var(--text-secondary)]">
            <span>No ideas match your filter.</span>
            <button
              type="button"
              className="btn-secondary !px-3 !py-1.5 !text-xs"
              onClick={() => {
                setQuery("");
                setFilter("ALL");
              }}
            >
              Reset filters
            </button>
          </div>
        </div>
      ) : (
        <div className="bezel-shell">
          <motion.ul
            aria-label="Ideas"
            variants={staggerListVariants}
            initial="initial"
            animate="animate"
            className="bezel-inner m-0 grid list-none divide-y divide-[var(--border-subtle)] overflow-hidden p-0"
          >
            {filteredIdeas.map((idea) => {
              const isOpen = open === idea.id;
              const dateStr = formatDate(idea.created_at);
              return (
                <motion.li
                  key={idea.id}
                  variants={staggerItemVariants}
                  className={`relative flex flex-wrap items-center gap-3 px-5 py-4 transition-colors ${
                    isOpen ? "bg-[var(--bg-subtle)]" : "hover:bg-[var(--bg-elevated)]"
                  }`}
                >
                  {isOpen && (
                    <span
                      aria-hidden
                      className="absolute inset-y-2.5 left-0 w-[2.5px] rounded-r-full bg-[var(--accent)]"
                    />
                  )}
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    className="cursor-pointer bg-transparent p-0 text-left font-[var(--font-display)] text-[0.95rem] font-semibold text-[var(--text-primary)] hover:text-[var(--accent)]"
                    onClick={() => void show(idea.id)}
                  >
                    {idea.title}
                  </button>{" "}
                  {idea.verdict ? (
                    <span className="badge" data-verdict={idea.verdict.verdict}>
                      {idea.verdict.verdict === "INSUFFICIENT_EVIDENCE"
                        ? "NOT ENOUGH EVIDENCE"
                        : idea.verdict.verdict}
                      {idea.verdict.score !== null && ` ${idea.verdict.score.toFixed(0)}/100`}
                    </span>
                  ) : (
                    <span
                      className="badge inline-flex items-center gap-1.5"
                      title="The run did not finish, or the page was closed before the result arrived. Validate the idea again to get a verdict."
                    >
                      <motion.span
                        aria-hidden
                        className="h-1.5 w-1.5 rounded-full bg-[var(--pivot-text)]"
                        animate={{ opacity: [1, 0.3, 1] }}
                        transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
                      />
                      no verdict yet
                    </span>
                  )}{" "}
                  <small className="ml-auto font-mono text-xs text-[var(--text-tertiary)]">
                    v{idea.latest_version ?? "-"} · {idea.source}
                    {dateStr ? ` · ${dateStr}` : ""}
                  </small>
                </motion.li>
              );
            })}
          </motion.ul>
        </div>
      )}

      {/* Expanded Versions Drawer */}
      <AnimatePresence mode="wait">
        {open && (
          <motion.section
            key={open}
            aria-label="Versions"
            variants={drawerVariants}
            initial="initial"
            animate="animate"
            exit="exit"
            className="bezel-shell"
          >
            <div className="bezel-inner grid gap-4 p-6">
              <div className="flex items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-3.5">
                <div className="grid gap-0.5">
                  <p className="eyebrow">Version history</p>
                  <h3>Versions of {title}</h3>
                </div>
                <button
                  type="button"
                  className="btn-secondary !px-3 !py-1 !text-xs"
                  onClick={() => setOpen(null)}
                >
                  Close
                </button>
              </div>

              {loadingVersions ? (
                <div className="grid gap-3">
                  <div className="skeleton h-16 w-full" />
                  <div className="skeleton h-16 w-full" />
                </div>
              ) : (
                <ol className="m-0 grid list-none gap-3 p-0">
                  {versions.map((v) => {
                    const side = { ideaId: open, version: v.version, title };
                    const checked = picked.some((p) => key(p) === key(side));
                    const dateStr = formatDate(v.created_at);
                    return (
                      <li
                        key={v.version}
                        className={`grid gap-2 rounded-xl border p-4 transition-colors ${
                          checked
                            ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                            : "border-[var(--border-subtle)] bg-[var(--bg-subtle)]"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <label
                            className="!flex cursor-pointer items-center gap-2.5 !text-sm !font-medium !text-[var(--text-primary)]"
                            title={!v.verdict ? "Only versions with a verdict can be compared" : undefined}
                          >
                            <input
                              className="h-4 w-4 accent-[var(--accent)]"
                              type="checkbox"
                              checked={checked}
                              disabled={!v.verdict}
                              onChange={() => toggle(side)}
                            />
                            <span>
                              v{v.version}: {v.verdict ? v.verdict.verdict : "no verdict"}
                            </span>
                          </label>
                          <div className="flex items-center gap-2">
                            {v.verdict?.score !== null && v.verdict && (
                              <span className="font-mono text-xs tabular-nums text-[var(--text-secondary)]">
                                {v.verdict.score.toFixed(0)}/100
                              </span>
                            )}
                            {dateStr && (
                              <span className="font-mono text-xs text-[var(--text-tertiary)]">
                                {dateStr}
                              </span>
                            )}
                          </div>
                        </div>
                        <p className="text-sm leading-relaxed text-[var(--text-secondary)]">{v.text}</p>
                      </li>
                    );
                  })}
                </ol>
              )}
            </div>
          </motion.section>
        )}
      </AnimatePresence>

      {/* Compare Bar / Floating Dock */}
      <motion.div
        variants={dockVariants}
        initial="initial"
        animate="animate"
        className={`flex flex-wrap items-center justify-between gap-4 rounded-2xl border px-5 py-4 transition-colors ${
          picked.length > 0
            ? "sticky bottom-4 z-10 border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-[var(--shadow-float)]"
            : "border-[var(--border-subtle)] bg-[var(--bg-surface)]"
        }`}
      >
        <div className="flex flex-wrap items-center gap-2 text-sm text-[var(--text-secondary)]">
          <span className="font-medium text-[var(--text-primary)]">Compare:</span>
          {picked.length === 0 ? (
            <span>tick two versions (of one idea or of two ideas)</span>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              {picked.map((p, idx) => (
                <span key={key(p)} className="inline-flex items-center gap-1.5">
                  {idx > 0 && <span className="text-xs text-[var(--text-tertiary)]">vs</span>}
                  <span className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)]">
                    {p.title} v{p.version}
                    <button
                      type="button"
                      aria-label={`Remove ${p.title} v${p.version}`}
                      onClick={() => removePick(p)}
                      className="cursor-pointer bg-transparent p-0 text-xs text-[var(--text-tertiary)] hover:text-[var(--text-primary)]"
                    >
                      ×
                    </button>
                  </span>
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          {picked.length > 0 && (
            <button
              type="button"
              className="btn-ghost !px-3 !py-1.5 !text-xs"
              onClick={() => {
                setPicked([]);
                setComparison(null);
              }}
            >
              Clear
            </button>
          )}
          <motion.button
            type="button"
            disabled={picked.length !== 2 || comparing}
            aria-busy={comparing}
            whileTap={{ scale: 0.985 }}
            className="btn-primary !rounded-xl"
            onClick={() => void compare()}
          >
            {comparing ? "Comparing..." : "Compare"}
          </motion.button>
        </div>
      </motion.div>

      {/* Side-by-Side Comparison Card */}
      <AnimatePresence>
        {comparison && (
          <motion.div
            key="comparison-card"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 6 }}
            transition={QUIET_SPRING}
            className="bezel-shell"
          >
            <div className="bezel-inner grid gap-5 p-6">
              {/* Overall score summary header */}
              <div className="grid gap-3 border-b border-[var(--border-subtle)] pb-5 sm:grid-cols-2">
                {[comparison.a, comparison.b].map((side, i) => (
                  <div
                    key={`${side.idea_id}-${side.version}-${i}`}
                    className="surface-inset flex items-center justify-between gap-3 px-4 py-3"
                  >
                    <div className="grid gap-1">
                      <span className="font-mono text-[0.68rem] text-[var(--text-tertiary)] uppercase">
                        {i === 0 ? "Baseline (A)" : "Comparison (B)"}
                      </span>
                      <span className="text-sm font-semibold text-[var(--text-primary)]">
                        {side.title} v{side.version}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="badge" data-verdict={side.verdict}>
                        {side.verdict}
                      </span>
                      {side.score !== null && (
                        <span className="font-mono text-sm font-semibold tabular-nums text-[var(--text-primary)]">
                          {side.score.toFixed(0)}/100
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>

              <div className="scrollbar-thin -mx-2 overflow-x-auto px-2">
                <table aria-label="Comparison" className="min-w-[520px]">
                  <thead>
                    <tr>
                      <th scope="col">Dimension</th>
                      <th scope="col">
                        {comparison.a.title} v{comparison.a.version} ({comparison.a.verdict})
                      </th>
                      <th scope="col">
                        {comparison.b.title} v{comparison.b.version} ({comparison.b.verdict})
                      </th>
                      <th scope="col">Change</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparison.dimensions.map((d) => {
                      const deltaClass =
                        d.delta === null
                          ? "text-[var(--text-tertiary)]"
                          : d.delta > 0
                            ? "text-[var(--go-text)]"
                            : d.delta < 0
                              ? "text-[var(--nogo-text)]"
                              : "text-[var(--text-secondary)]";
                      return (
                        <tr key={d.dimension} data-dimension={d.dimension}>
                          <td className="font-medium">{DIMENSION_LABEL[d.dimension] ?? d.dimension}</td>
                          <td className="font-mono tabular-nums">{fmt(d.a)}</td>
                          <td className="font-mono tabular-nums">{fmt(d.b)}</td>
                          <td className={`font-mono font-semibold tabular-nums ${deltaClass}`}>
                            {d.delta === null ? "" : `${d.delta > 0 ? "+" : ""}${d.delta.toFixed(1)}`}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
