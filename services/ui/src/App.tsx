import { AnimatePresence, motion } from "motion/react";
import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Api, GatewayHistory, setUnauthorizedHandler } from "./api";
import { appConfig } from "./config";
import { AuthPage } from "./pages/AuthPage";
import { DiscoverPage } from "./pages/DiscoverPage";
import { HistoryPage } from "./pages/HistoryPage";
import { ProfilePage } from "./pages/ProfilePage";
import { ValidatePage } from "./pages/ValidatePage";

const TOKEN_KEY = "gonogo.token"; // sessionStorage: gone when the tab closes
type Page = "discover" | "validate" | "history" | "profile";

const icon = (d: string) => (
  <svg aria-hidden viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
    <path d={d} />
  </svg>
);
const NAV: { id: Page; label: string; icon: ReactNode; title: string; blurb: string }[] = [
  {
    id: "discover",
    label: "Discover",
    icon: icon("M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4z M19 17l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z"),
    title: "Find ideas that fit you",
    blurb: "Agents debate gaps in the market and rank ideas for your skills and time.",
  },
  {
    id: "validate",
    label: "Validate",
    icon: icon("M9 12l2 2 4-4 M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z"),
    title: "Go / No-Go check",
    blurb: "Evidence from real sources, scored by agents, decided by a deterministic engine.",
  },
  {
    id: "history",
    label: "History",
    icon: icon("M3 12a9 9 0 1 0 3-6.7L3 8 M3 3v5h5 M12 7v5l3 2"),
    title: "Your ideas over time",
    blurb: "Every version and verdict, side by side.",
  },
  {
    id: "profile",
    label: "Profile",
    icon: icon("M20 21a8 8 0 0 0-16 0 M12 13a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"),
    title: "What you bring",
    blurb: "Skills, time and goal shape every score; change them and only feasibility re-runs.",
  },
];

function Logo() {
  return (
    <div className="flex items-center gap-3">
      <div className="relative grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-[#8b7cff] to-[#22d3ee] shadow-[0_8px_30px_-6px_rgb(139_124_255/0.7)]">
        <div className="h-3.5 w-3.5 rounded-full border-2 border-white/90" />
      </div>
      <div className="leading-tight">
        <h1 className="text-[0.95rem]">GoNoGo</h1>
        <p className="text-[0.7rem] text-[var(--color-muted)]">Idea Generator with Go / No-Go</p>
      </div>
    </div>
  );
}

export function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(TOKEN_KEY));
  const [page, setPage] = useState<Page>("discover");
  const api = useMemo(() => new Api(token), [token]);
  const runs = useMemo(() => new GatewayHistory(token), [token]);

  function loggedIn(value: string) {
    sessionStorage.setItem(TOKEN_KEY, value);
    setToken(value);
  }

  function logOut() {
    sessionStorage.removeItem(TOKEN_KEY);
    setToken(null);
  }

  useEffect(() => {
    setUnauthorizedHandler(logOut); // token expired (60 min) or revoked: back to login
    return () => setUnauthorizedHandler(null);
  }, []);

  if (!token) return <AuthPage api={api} onLoggedIn={loggedIn} />;

  const current = NAV.find((n) => n.id === page) ?? NAV[0];
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[260px_1fr]">
      <aside className="sticky top-0 z-20 flex flex-col gap-6 border-b border-[var(--color-line)] bg-[rgb(5_6_10/0.7)] p-5 backdrop-blur-xl lg:h-screen lg:border-r lg:border-b-0">
        <Logo />
        <nav className="flex gap-1 overflow-x-auto lg:flex-col">
          {NAV.map((n) => (
            <button
              key={n.id}
              onClick={() => setPage(n.id)}
              aria-current={page === n.id ? "page" : undefined}
              className={`btn-ghost flex items-center gap-3 !justify-start border-transparent text-left whitespace-nowrap ${
                page === n.id
                  ? "!border-[var(--color-line-strong)] !bg-white/[0.07] !text-white"
                  : "!bg-transparent !text-[var(--color-muted)] hover:!text-white"
              }`}
            >
              {n.icon}
              {n.label}
            </button>
          ))}
        </nav>
        <div className="mt-auto hidden flex-col gap-3 lg:flex">
          <div className="rounded-xl border border-[var(--color-line)] bg-white/[0.02] p-3 text-xs text-[var(--color-muted)]">
            <p className="mb-1 font-semibold text-[var(--color-text)]">No model decides the verdict</p>
            Agents score with evidence; a tested engine applies the rules.
          </div>
          <button onClick={logOut} className="btn-ghost">
            Log out
          </button>
        </div>
      </aside>

      <main className="mx-auto w-full max-w-6xl px-5 py-8 lg:px-10 lg:py-12">
        <AnimatePresence mode="wait">
          <motion.div
            key={page}
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.3, ease: "easeOut" }}
            className="grid gap-8"
          >
            <header className="grid gap-2">
              <p className="eyebrow">{current.title}</p>
              <p className="max-w-2xl text-[var(--color-muted)]">{current.blurb}</p>
            </header>
            {page === "validate" ? (
              <ValidatePage ideas={runs} />
            ) : page === "history" ? (
              <HistoryPage history={runs} />
            ) : page === "profile" ? (
              <ProfilePage api={api} />
            ) : (
              <DiscoverPage runs={runs} />
            )}
          </motion.div>
        </AnimatePresence>
        <footer className="mt-16 flex items-center justify-between border-t border-[var(--color-line)] pt-6 text-xs text-[var(--color-faint)]">
          <small>API: {appConfig().apiBaseUrl}</small>
          <button onClick={logOut} className="btn-ghost lg:hidden">
            Log out
          </button>
        </footer>
      </main>
    </div>
  );
}
