import { AnimatePresence, motion } from "motion/react";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { Api, GatewayHistory, setUnauthorizedHandler } from "./api";
import { appConfig } from "./config";
import { modalSheetVariants, pageVariants, TACTILE_SPRING } from "./motion";
import { AuthPage } from "./pages/AuthPage";
import { DiscoverPage } from "./pages/DiscoverPage";
import { HistoryPage } from "./pages/HistoryPage";
import { LandingPage } from "./pages/LandingPage";
import { ProfilePage } from "./pages/ProfilePage";
import { ValidatePage } from "./pages/ValidatePage";
import { ThemeToggle, useTheme } from "./theme";

const TOKEN_KEY = "gonogo.token"; // sessionStorage: gone when the tab closes
const VALIDATE_KEY = "gonogo.validate"; // the run in progress and the draft, per tab
const SIDEBAR_KEY = "gonogo.sidebar";
type Page = "discover" | "validate" | "history" | "profile";
type PublicView = "landing" | "login" | "register";
type LegalDoc = "terms" | "privacy" | null;

const PAGES: ReadonlySet<string> = new Set(["discover", "validate", "history", "profile"]);

function pageFromHash(): Page {
  const raw = window.location.hash.replace(/^#\/?/, "");
  return PAGES.has(raw) ? (raw as Page) : "discover";
}

function publicViewFromHash(): PublicView {
  const raw = window.location.hash.replace(/^#\/?/, "");
  if (raw === "login" || raw === "register") return raw;
  return "landing";
}

function readSidebarCollapsed(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_KEY) === "collapsed";
  } catch {
    return false;
  }
}

const icon = (d: string) => (
  <svg
    aria-hidden
    viewBox="0 0 24 24"
    className="h-[17px] w-[17px] shrink-0"
    fill="none"
    stroke="currentColor"
    strokeWidth={1.65}
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <path d={d} />
  </svg>
);

const NAV: { id: Page; idx: string; label: string; icon: ReactNode; summary: string }[] = [
  {
    id: "discover",
    idx: "01",
    label: "Discover",
    icon: icon("M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z M16.24 7.76l-2.12 6.36-6.36 2.12 2.12-6.36 6.36-2.12z"),
    summary: "Ranked ideas matched to your profile",
  },
  {
    id: "validate",
    idx: "02",
    label: "Validate",
    icon: icon("M9 12.75 11.25 15 15 9.75 M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z"),
    summary: "Evidence-backed Go / No-Go verdict",
  },
  {
    id: "history",
    idx: "03",
    label: "History",
    icon: icon("M3 12a9 9 0 1 0 3-6.7L3 8 M3 3v5h5 M12 7v5l3 2"),
    summary: "Past ideas, versions & comparison",
  },
  {
    id: "profile",
    idx: "04",
    label: "Profile",
    icon: icon("M20 21a8 8 0 0 0-16 0 M12 13a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"),
    summary: "Skills, time & compute constraints",
  },
];

export function BrandMark({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <div
        aria-hidden
        className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)]"
      >
        <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none">
          <circle cx="10" cy="10" r="7" stroke="var(--accent)" strokeWidth="1.75" />
          <path d="M7.2 10.2 9.1 12.1 13.2 8" stroke="var(--text-primary)" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
      {!compact && (
        <div className="leading-tight">
          <span className="block font-[var(--font-display)] text-[0.95rem] font-semibold tracking-tight text-[var(--text-primary)]">
            GoNoGo
          </span>
          <span className="block text-[0.68rem] text-[var(--text-tertiary)]">Idea Verdict Engine</span>
        </div>
      )}
    </div>
  );
}

function LogoutIcon() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-4 w-4 shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
      <path d="M16 17l5-5-5-5" />
      <path d="M21 12H9" />
    </svg>
  );
}

function CollapseIcon({ collapsed }: { collapsed: boolean }) {
  return (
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
      <rect x="3" y="4" width="18" height="16" rx="2.5" />
      <path d="M9 4v16" />
      {collapsed ? <path d="m13 9 3 3-3 3" /> : <path d="m16 9-3 3 3 3" />}
    </svg>
  );
}

function LegalDialog({ doc, onClose }: { doc: LegalDoc; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);

  const supportsShowModal =
    typeof HTMLDialogElement !== "undefined" && typeof HTMLDialogElement.prototype.showModal === "function";

  useEffect(() => {
    const el = ref.current;
    if (!el || !doc || !supportsShowModal) return;
    if (!el.open) el.showModal();
  }, [doc, supportsShowModal]);

  if (!doc) return null;
  const isTerms = doc === "terms";
  return (
    <dialog
      ref={ref}
      open={!supportsShowModal || undefined}
      aria-labelledby="legal-dialog-title"
      className="gonogo-dialog"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <motion.div
        variants={modalSheetVariants}
        initial="initial"
        animate="animate"
        exit="exit"
        className="surface-card grid gap-4 p-6"
      >
        <p className="eyebrow">{isTerms ? "Terms of Service" : "Privacy Policy"}</p>
        <h3 id="legal-dialog-title">
          {isTerms ? "Academic & evaluation use" : "How your data is handled"}
        </h3>
        <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
          {isTerms
            ? "GoNoGo is an interactive decision-support tool developed for CS4032 Software Construction and Development. Verdicts combine public-source evidence with deterministic rubric scoring and should be used alongside independent research."
            : "Your session token is stored only in browser sessionStorage and cleared when the tab closes. Submitted ideas, versions, and profile constraints are stored strictly to compute and compare your verdicts."}
        </p>
        <div className="flex justify-end pt-1">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Close
          </button>
        </div>
      </motion.div>
    </dialog>
  );
}

export function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(TOKEN_KEY));
  const [page, setPage] = useState<Page>(pageFromHash);
  const [collapsed, setCollapsed] = useState<boolean>(readSidebarCollapsed);
  const [publicView, setPublicView] = useState<PublicView>(publicViewFromHash);
  const [prefillEmail, setPrefillEmail] = useState("");
  const [legalDoc, setLegalDoc] = useState<LegalDoc>(null);
  const { theme, setTheme } = useTheme();
  const api = useMemo(() => new Api(token), [token]);
  const runs = useMemo(() => new GatewayHistory(token), [token]);

  function toggleSidebar() {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(SIDEBAR_KEY, next ? "collapsed" : "expanded");
      } catch {
        // ignore
      }
      return next;
    });
  }

  function navigate(next: Page) {
    setPage(next);
    if (window.location.hash !== `#${next}`) {
      window.history.pushState(null, "", `#${next}`);
    }
  }

  function openAuth(mode: "login" | "register", email = "") {
    setPrefillEmail(email);
    setPublicView(mode);
    window.history.pushState(null, "", `#${mode}`);
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  function backToLanding() {
    setPublicView("landing");
    window.history.pushState(null, "", window.location.pathname);
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  useEffect(() => {
    const onHash = () => {
      setPage(pageFromHash());
      setPublicView(publicViewFromHash());
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  function loggedIn(value: string) {
    sessionStorage.setItem(TOKEN_KEY, value);
    setToken(value);
    navigate("discover");
  }

  function logOut() {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(VALIDATE_KEY);
    setToken(null);
    setPublicView("landing");
    window.history.replaceState(null, "", window.location.pathname);
  }

  useEffect(() => {
    setUnauthorizedHandler(logOut);
    return () => setUnauthorizedHandler(null);
  }, []);

  if (!token) {
    return (
      <>
        {publicView === "landing" ? (
          <LandingPage
            theme={theme}
            onThemeChange={setTheme}
            onNavigateAuth={openAuth}
            onOpenLegal={setLegalDoc}
          />
        ) : (
          <AuthPage
            key={`${publicView}-${prefillEmail}`}
            api={api}
            onLoggedIn={loggedIn}
            initialMode={publicView}
            initialEmail={prefillEmail}
            onBack={backToLanding}
            theme={theme}
            onThemeChange={setTheme}
          />
        )}
        <AnimatePresence>
          {legalDoc && <LegalDialog doc={legalDoc} onClose={() => setLegalDoc(null)} />}
        </AnimatePresence>
      </>
    );
  }

  const current = NAV.find((n) => n.id === page) ?? NAV[0];

  return (
    <div
      className={`min-h-screen bg-[var(--bg-canvas)] transition-[grid-template-columns] duration-200 lg:grid ${
        collapsed ? "lg:grid-cols-[76px_1fr]" : "lg:grid-cols-[244px_1fr]"
      }`}
    >
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-[var(--accent)] focus:px-3 focus:py-2 focus:text-sm focus:font-semibold focus:text-[var(--accent-ink)]"
      >
        Skip to main content
      </a>

      {/* Collapsible Sidebar */}
      <aside
        className={`sticky top-0 z-20 flex flex-col gap-5 border-b border-[var(--border-subtle)] bg-[var(--bg-sidebar)] py-4 lg:h-screen lg:border-r lg:border-b-0 lg:py-5 ${
          collapsed ? "px-3" : "px-4"
        }`}
      >
        <div className={`flex items-center gap-2 ${collapsed ? "justify-center" : "justify-between px-1"}`}>
          <BrandMark compact={collapsed} />
          <div className="flex items-center gap-2">
            <div className="lg:hidden">
              <ThemeToggle theme={theme} onChange={setTheme} layoutGroup="theme-pill-mobile" />
            </div>
            {!collapsed && (
              <button
                type="button"
                onClick={toggleSidebar}
                aria-label="Collapse sidebar"
                title="Collapse sidebar"
                className="btn-ghost hidden !p-1.5 lg:inline-flex"
              >
                <CollapseIcon collapsed={false} />
              </button>
            )}
          </div>
        </div>

        {collapsed && (
          <button
            type="button"
            onClick={toggleSidebar}
            aria-label="Expand sidebar"
            title="Expand sidebar"
            className="btn-ghost mx-auto hidden !p-1.5 lg:inline-flex"
          >
            <CollapseIcon collapsed />
          </button>
        )}

        <nav aria-label="Primary navigation" className="flex gap-1 overflow-x-auto lg:flex-col">
          {NAV.map((item) => {
            const active = page === item.id;
            return (
              <button
                key={item.id}
                type="button"
                title={collapsed ? item.label : undefined}
                onClick={() => navigate(item.id)}
                aria-current={active ? "page" : undefined}
                className={`relative z-0 flex cursor-pointer items-center rounded-xl py-2.5 text-left text-sm font-medium whitespace-nowrap transition-colors ${
                  collapsed ? "justify-center px-2.5" : "gap-2.5 px-3"
                } ${
                  active
                    ? "text-[var(--text-primary)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="nav-pill"
                    transition={TACTILE_SPRING}
                    className="absolute inset-0 -z-10 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-xs"
                  >
                    <span
                      aria-hidden
                      className="absolute top-1/2 left-0 hidden h-4 w-[2.5px] -translate-y-1/2 rounded-r-full bg-[var(--accent)] lg:block"
                    />
                  </motion.span>
                )}
                <span className={active ? "text-[var(--accent)]" : "text-[var(--text-tertiary)]"}>
                  {item.icon}
                </span>
                {!collapsed && (
                  <>
                    <span className="flex-1">{item.label}</span>
                    <span className="hidden font-mono text-[0.65rem] text-[var(--text-tertiary)] lg:inline">
                      {item.idx}
                    </span>
                  </>
                )}
              </button>
            );
          })}
        </nav>

        <div className={`mt-auto hidden flex-col gap-2.5 lg:flex ${collapsed ? "items-center" : ""}`}>
          {collapsed ? (
            <button
              type="button"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
              title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
              className="btn-secondary !h-10 !w-10 !p-0"
            >
              {theme === "dark" ? (
                <svg aria-hidden viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round">
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41" />
                </svg>
              ) : (
                <svg aria-hidden viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round">
                  <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                </svg>
              )}
            </button>
          ) : (
            <ThemeToggle theme={theme} onChange={setTheme} layoutGroup="theme-pill-desktop" />
          )}

          <button
            type="button"
            onClick={logOut}
            title={collapsed ? "Log out" : undefined}
            aria-label="Log out"
            className={`btn-danger ${collapsed ? "!h-10 !w-10 !p-0" : "w-full justify-center"}`}
          >
            <LogoutIcon />
            {!collapsed && <span>Log out</span>}
          </button>
        </div>
      </aside>

      <div className="flex min-h-screen flex-col">
        {/* Compact Workspace Context Bar with Active View Tabs */}
        <header className="sticky top-0 z-10 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)]/90 backdrop-blur-md">
          <div className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-3 px-5 py-3 sm:px-8 lg:px-10">
            <div className="flex items-center gap-2.5 text-sm">
              <span className="font-mono text-xs text-[var(--accent)]">{current.idx}</span>
              <h1 className="text-base font-semibold tracking-tight text-[var(--text-primary)]">
                {current.label}
              </h1>
              <span className="hidden text-xs text-[var(--text-tertiary)] sm:inline">
                · {current.summary}
              </span>
            </div>

            {/* Inline Quick-View Tabs */}
            <div
              role="tablist"
              aria-label="Workspace tabs"
              className="hidden items-center gap-0.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-sidebar)] p-0.5 md:inline-flex"
            >
              {NAV.map((tab) => {
                const active = page === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => navigate(tab.id)}
                    className={`relative z-0 cursor-pointer rounded-lg px-3 py-1 text-xs font-medium transition-colors ${
                      active
                        ? "text-[var(--text-primary)]"
                        : "text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="workspace-top-tab"
                        transition={TACTILE_SPRING}
                        className="absolute inset-0 -z-10 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-xs"
                      />
                    )}
                    {tab.label}
                  </button>
                );
              })}
            </div>
          </div>
        </header>

        <main
          id="main-content"
          className="mx-auto w-full max-w-5xl flex-1 px-5 py-7 sm:px-8 lg:px-10 lg:py-8"
        >
          <AnimatePresence mode="wait">
            <motion.div
              key={page}
              variants={pageVariants}
              initial="initial"
              animate="animate"
              exit="exit"
              className="grid gap-6"
            >
              {page === "validate" ? (
                <ValidatePage ideas={runs} persistKey={VALIDATE_KEY} />
              ) : page === "history" ? (
                <HistoryPage history={runs} />
              ) : page === "profile" ? (
                <ProfilePage api={api} />
              ) : (
                <DiscoverPage runs={runs} onOpenProfile={() => navigate("profile")} />
              )}
            </motion.div>
          </AnimatePresence>
        </main>

        <footer className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-4 border-t border-[var(--border-subtle)] px-5 py-4 text-xs text-[var(--text-tertiary)] sm:px-8 lg:px-10">
          <div className="flex flex-wrap items-center gap-4">
            <span>GoNoGo · CS4032</span>
            <button
              type="button"
              onClick={() => setLegalDoc("terms")}
              className="cursor-pointer bg-transparent p-0 text-xs text-[var(--text-tertiary)] underline-offset-4 hover:text-[var(--text-primary)] hover:underline"
            >
              Terms
            </button>
            <button
              type="button"
              onClick={() => setLegalDoc("privacy")}
              className="cursor-pointer bg-transparent p-0 text-xs text-[var(--text-tertiary)] underline-offset-4 hover:text-[var(--text-primary)] hover:underline"
            >
              Privacy
            </button>
          </div>
          <div className="flex items-center gap-3">
            <span className="font-mono text-[0.72rem]">API: {appConfig().apiBaseUrl}</span>
            <button type="button" onClick={logOut} className="btn-danger !px-3 !py-1 !text-xs lg:hidden">
              <LogoutIcon />
              <span>Log out</span>
            </button>
          </div>
        </footer>
      </div>

      <AnimatePresence>
        {legalDoc && <LegalDialog doc={legalDoc} onClose={() => setLegalDoc(null)} />}
      </AnimatePresence>
    </div>
  );
}
