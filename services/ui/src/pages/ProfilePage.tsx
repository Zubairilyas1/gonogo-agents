import { type FormEvent, useEffect, useState } from "react";
import { Api, type Compute, type Goal, type ProfileIn } from "../api";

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

export function ProfilePage({ api }: Props) {
  const [form, setForm] = useState<ProfileForm>(EMPTY);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    api.getProfile().then(
      (p) => {
        if (!p) return;
        setForm({
          skills: p.skills.join(", "),
          hours_per_week: String(p.hours_per_week),
          weeks_available: String(p.weeks_available),
          team_size: String(p.team_size),
          compute: p.compute,
          goal: p.goal,
          interests: p.interests.join(", "),
        });
      },
      (e: Error) => setMessage(e.message),
    );
  }, [api]);

  const field = (name: keyof ProfileForm) => ({
    value: form[name],
    onChange: (e: { target: { value: string } }) => setForm({ ...form, [name]: e.target.value }),
  });

  async function submit(event: FormEvent) {
    event.preventDefault();
    const profile = toProfile(form);
    if (typeof profile === "string") {
      setMessage(profile);
      return;
    }
    try {
      const saved = await api.saveProfile(profile);
      setMessage(`Saved (version ${saved.version}).`);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not save.");
    }
  }

  return (
    <form onSubmit={submit} aria-label="Profile" className="glass panel grid max-w-3xl !p-7 sm:grid-cols-2">
      <h2 className="sm:col-span-2">Your profile</h2>
      <label className="sm:col-span-2">
        Skills (comma separated)
        <input {...field("skills")} />
      </label>
      <label>
        Hours per week
        <input type="number" step="0.5" {...field("hours_per_week")} />
      </label>
      <label>
        Weeks available
        <input type="number" {...field("weeks_available")} />
      </label>
      <label>
        Team size
        <input type="number" {...field("team_size")} />
      </label>
      <label>
        Compute
        <select {...field("compute")}>
          <option value="laptop">Laptop</option>
          <option value="free_gpu">Free GPU (Colab, Kaggle)</option>
          <option value="paid">Paid compute</option>
        </select>
      </label>
      <label>
        Goal
        <select {...field("goal")}>
          <option value="startup">Startup</option>
          <option value="portfolio">Portfolio</option>
          <option value="course_project">Course project</option>
        </select>
      </label>
      <label className="sm:col-span-2">
        Interests (comma separated)
        <input {...field("interests")} />
      </label>
      {message && (
        <p role="status" className="sm:col-span-2">
          {message}
        </p>
      )}
      <button type="submit" className="justify-self-start px-6 sm:col-span-2">
        Save profile
      </button>
    </form>
  );
}
