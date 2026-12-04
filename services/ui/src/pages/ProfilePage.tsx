import { motion } from "motion/react";
import { type FormEvent, useEffect, useMemo, useState } from "react";
import { Api, type Compute, type Goal, type ProfileIn } from "../api";
import { useToast } from "../components/Toast";

interface Props {
  api: Api;
}

export interface ProfileForm {
  skills: string;
  hours_per_week: string;
  weeks_available: string;
  team_size: string;
  compute: Compute;
  goal: Goal;
  interests: string;
}

const EMPTY: ProfileForm = {
  skills: "",
  hours_per_week: "10",
  weeks_available: "12",
  team_size: "1",
  compute: "laptop",
  goal: "portfolio",
  interests: "",
};

const COMPUTE_LABEL: Record<Compute, string> = {
  laptop: "Laptop",
  free_gpu: "Free GPU",
  paid: "Paid compute",
};

const GOAL_LABEL: Record<Goal, string> = {
  startup: "Startup",
  portfolio: "Portfolio",
  course_project: "Course project",
};

const list = (text: string) =>
  text
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

/** Same limits as the gateway, so students see a clear message instead of a 422. */
export function toProfile(form: ProfileForm): ProfileIn | string {
  const hours = Number(form.hours_per_week);
  const weeks = Number(form.weeks_available);
  const team = Number(form.team_size);
  if (!(hours > 0 && hours <= 80)) return "Hours per week must be more than 0 and at most 80.";
  if (!(Number.isInteger(weeks) && weeks >= 1 && weeks <= 52))
    return "Weeks available must be a whole number from 1 to 52.";
  if (!(Number.isInteger(team) && team >= 1 && team <= 10))
    return "Team size must be a whole number from 1 to 10.";
  return {
    skills: list(form.skills),
    hours_per_week: hours,
    weeks_available: weeks,
    team_size: team,
    compute: form.compute,
    goal: form.goal,
    interests: list(form.interests),
  };
}

function ProfileSkeleton() {
  return (
    <div aria-label="Loading profile" className="bezel-shell max-w-3xl">
      <div className="bezel-inner grid gap-6 p-7">
        <div className="grid gap-2">
          <div className="skeleton h-6 w-40" />
          <div className="skeleton h-4 w-64" />
        </div>
        <div className="skeleton h-11 w-full" />
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="skeleton h-11 w-full" />
          <div className="skeleton h-11 w-full" />
          <div className="skeleton h-11 w-full" />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="skeleton h-11 w-full" />
          <div className="skeleton h-11 w-full" />
        </div>
        <div className="skeleton h-11 w-full" />
      </div>
    </div>
  );
}

export function ProfilePage({ api }: Props) {
  const [form, setForm] = useState<ProfileForm>(EMPTY);
  const [baseline, setBaseline] = useState<ProfileForm>(EMPTY);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [meta, setMeta] = useState<{ version: number; updatedAt: string } | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const toast = useToast();

  useEffect(() => {
    let active = true;
    setLoading(true);
    setErrorMessage(null);
    api.getProfile().then(
      (p) => {
        if (!active) return;
        if (p) {
          const loaded: ProfileForm = {
            skills: p.skills.join(", "),
            hours_per_week: String(p.hours_per_week),
            weeks_available: String(p.weeks_available),
            team_size: String(p.team_size),
            compute: p.compute,
            goal: p.goal,
            interests: p.interests.join(", "),
          };
          setForm(loaded);
          setBaseline(loaded);
          setMeta({ version: p.version, updatedAt: p.updated_at });
        }
        setLoading(false);
      },
      (e: Error) => {
        if (!active) return;
        setErrorMessage(e.message);
        setLoading(false);
      },
    );
    return () => {
      active = false;
    };
  }, [api]);

  const dirty = useMemo(() => JSON.stringify(form) !== JSON.stringify(baseline), [form, baseline]);
  const skillTags = useMemo(() => list(form.skills), [form.skills]);
  const interestTags = useMemo(() => list(form.interests), [form.interests]);

  const totalHours = useMemo(() => {
    const h = Number(form.hours_per_week);
    const w = Number(form.weeks_available);
    const t = Number(form.team_size);
    if (!(h > 0 && w > 0 && t > 0)) return null;
    return Math.round(h * w * t);
  }, [form.hours_per_week, form.weeks_available, form.team_size]);

  const field = (name: keyof ProfileForm) => ({
    value: form[name],
    onChange: (e: { target: { value: string } }) => {
      setStatusMessage(null);
      setErrorMessage(null);
      setForm({ ...form, [name]: e.target.value });
    },
  });

  async function submit(event: FormEvent) {
    event.preventDefault();
    setStatusMessage(null);
    setErrorMessage(null);
    const profile = toProfile(form);
    if (typeof profile === "string") {
      setErrorMessage(profile);
      return;
    }
    setSaving(true);
    try {
      const saved = await api.saveProfile(profile);
      setBaseline(form);
      setMeta({ version: saved.version, updatedAt: saved.updated_at });
      const msg = `Saved (version ${saved.version}).`;
      setStatusMessage(msg);
      toast(`Profile saved (v${saved.version})`, "success");
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not save.";
      setErrorMessage(msg);
      toast(msg, "error");
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <ProfileSkeleton />;

  return (
    <div className="grid max-w-3xl gap-6">
      {/* Live Engineering Capacity Telemetry Bar */}
      <div className="bezel-shell">
        <div className="bezel-inner grid grid-cols-2 divide-y divide-[var(--border-subtle)] sm:grid-cols-4 sm:divide-x sm:divide-y-0">
          <div className="grid gap-1 px-4 py-3.5">
            <span className="font-mono text-[0.65rem] tracking-wider text-[var(--text-tertiary)] uppercase">
              Total capacity
            </span>
            <span className="font-mono text-lg font-semibold text-[var(--accent)] tabular-nums">
              {totalHours === null ? "—" : `${totalHours.toLocaleString()} hrs`}
            </span>
          </div>
          <div className="grid gap-1 px-4 py-3.5">
            <span className="font-mono text-[0.65rem] tracking-wider text-[var(--text-tertiary)] uppercase">
              Skills listed
            </span>
            <span className="font-mono text-lg font-semibold text-[var(--text-primary)] tabular-nums">
              {skillTags.length}
            </span>
          </div>
          <div className="grid gap-1 px-4 py-3.5">
            <span className="font-mono text-[0.65rem] tracking-wider text-[var(--text-tertiary)] uppercase">
              Compute
            </span>
            <span className="text-sm font-semibold text-[var(--text-primary)]">
              {COMPUTE_LABEL[form.compute]}
            </span>
          </div>
          <div className="grid gap-1 px-4 py-3.5">
            <span className="font-mono text-[0.65rem] tracking-wider text-[var(--text-tertiary)] uppercase">
              Target goal
            </span>
            <span className="text-sm font-semibold text-[var(--text-primary)]">
              {GOAL_LABEL[form.goal]}
            </span>
          </div>
        </div>
      </div>

      {/* Sculpted Double-Bezel Profile Form */}
      <div className="bezel-shell">
        <form onSubmit={submit} aria-label="Profile" className="bezel-inner grid gap-7 p-6 sm:p-8">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
            <h2>Your profile</h2>
            <div className="flex items-center gap-2">
              {meta && <span className="badge font-mono">v{meta.version}</span>}
              {dirty && (
                <span className="badge" data-stability="BORDERLINE">
                  Unsaved
                </span>
              )}
            </div>
          </div>

          {/* 01: Skills & Interests */}
          <fieldset className="m-0 grid gap-5 border-0 p-0">
            <legend className="mb-3 font-mono text-[0.7rem] font-medium tracking-widest text-[var(--accent)] uppercase">
              01 / Skills &amp; Interests
            </legend>

            <div className="grid gap-2">
              <label>
                Skills (comma separated)
                <input
                  placeholder="e.g. Python, React, PostgreSQL, Docker"
                  className="!h-11 !rounded-xl shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
                  {...field("skills")}
                />
              </label>
              {skillTags.length > 0 && (
                <div className="flex flex-wrap gap-1.5" aria-hidden>
                  {skillTags.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-2.5 py-0.5 font-mono text-[0.72rem] text-[var(--text-secondary)]"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="grid gap-2">
              <label>
                Interests (comma separated)
                <input
                  placeholder="e.g. developer tools, edtech, healthcare"
                  className="!h-11 !rounded-xl shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
                  {...field("interests")}
                />
              </label>
              {interestTags.length > 0 && (
                <div className="flex flex-wrap gap-1.5" aria-hidden>
                  {interestTags.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-2.5 py-0.5 font-mono text-[0.72rem] text-[var(--text-secondary)]"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </fieldset>

          {/* 02: Availability & Team */}
          <fieldset className="m-0 grid gap-4 border-t border-[var(--border-subtle)] pt-6 sm:grid-cols-3">
            <legend className="mb-3 font-mono text-[0.7rem] font-medium tracking-widest text-[var(--accent)] uppercase">
              02 / Time &amp; Team
            </legend>
            <label>
              Hours per week
              <input
                type="number"
                min={0.5}
                max={80}
                step="0.5"
                className="!h-11 !rounded-xl font-mono tabular-nums shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
                {...field("hours_per_week")}
              />
              <span className="text-[0.72rem] font-normal text-[var(--text-tertiary)]">1 – 80 hrs/wk</span>
            </label>
            <label>
              Weeks available
              <input
                type="number"
                min={1}
                max={52}
                step={1}
                className="!h-11 !rounded-xl font-mono tabular-nums shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
                {...field("weeks_available")}
              />
              <span className="text-[0.72rem] font-normal text-[var(--text-tertiary)]">1 – 52 weeks</span>
            </label>
            <label>
              Team size
              <input
                type="number"
                min={1}
                max={10}
                step={1}
                className="!h-11 !rounded-xl font-mono tabular-nums shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
                {...field("team_size")}
              />
              <span className="text-[0.72rem] font-normal text-[var(--text-tertiary)]">1 – 10 people</span>
            </label>
          </fieldset>

          {/* 03: Resources & Goal */}
          <fieldset className="m-0 grid gap-4 border-t border-[var(--border-subtle)] pt-6 sm:grid-cols-2">
            <legend className="mb-3 font-mono text-[0.7rem] font-medium tracking-widest text-[var(--accent)] uppercase">
              03 / Resources &amp; Goal
            </legend>
            <label>
              Compute
              <select className="!h-11 !rounded-xl shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]" {...field("compute")}>
                <option value="laptop">Laptop</option>
                <option value="free_gpu">Free GPU (Colab, Kaggle)</option>
                <option value="paid">Paid compute</option>
              </select>
            </label>
            <label>
              Goal
              <select className="!h-11 !rounded-xl shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]" {...field("goal")}>
                <option value="startup">Startup</option>
                <option value="portfolio">Portfolio</option>
                <option value="course_project">Course project</option>
              </select>
            </label>
          </fieldset>

          {errorMessage && <p role="alert">{errorMessage}</p>}
          {statusMessage && (
            <motion.p
              role="status"
              key={statusMessage}
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              className="inline-flex items-center gap-2"
            >
              <svg aria-hidden viewBox="0 0 24 24" className="h-4 w-4 text-[var(--go-text)]" fill="none" stroke="currentColor" strokeWidth="3">
                <motion.path
                  d="M5 12.5 10 17 19 7"
                  initial={{ pathLength: 0 }}
                  animate={{ pathLength: 1 }}
                  transition={{ duration: 0.45, ease: "easeOut" }}
                />
              </svg>
              {statusMessage}
            </motion.p>
          )}

          <div className="flex items-center gap-3 border-t border-[var(--border-subtle)] pt-5">
            <motion.button
              type="submit"
              disabled={saving}
              aria-busy={saving}
              whileTap={{ scale: 0.985 }}
              className="btn-primary !h-11 !rounded-xl px-6"
            >
              {saving ? "Saving..." : "Save profile"}
            </motion.button>
          </div>
        </form>
      </div>
    </div>
  );
}
