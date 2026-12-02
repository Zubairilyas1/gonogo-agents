import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Api, messageOf } from "./api";
import { appConfig } from "./config";
import { ProfilePage, toProfile, type ProfileForm } from "./pages/ProfilePage";

const FORM: ProfileForm = {
  skills: "python, react , ",
  hours_per_week: "10",
  weeks_available: "12",
  team_size: "2",
  compute: "laptop",
  goal: "portfolio",
  interests: "edtech",
};

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  delete window.__GONOGO_CONFIG__;
});

test("API address comes from runtime config, without a trailing slash", () => {
  window.__GONOGO_CONFIG__ = { apiBaseUrl: "https://api.example.test/" };
  expect(appConfig().apiBaseUrl).toBe("https://api.example.test");
  delete window.__GONOGO_CONFIG__;
  expect(appConfig().apiBaseUrl).toBe("/api");
});

test("form becomes a profile with lists split and numbers checked", () => {
  expect(toProfile(FORM)).toEqual({
    skills: ["python", "react"],
    hours_per_week: 10,
    weeks_available: 12,
    team_size: 2,
    compute: "laptop",
    goal: "portfolio",
    interests: ["edtech"],
  });
  expect(toProfile({ ...FORM, hours_per_week: "0" })).toMatch(/Hours per week/);
  expect(toProfile({ ...FORM, weeks_available: "60" })).toMatch(/Weeks available/);
  expect(toProfile({ ...FORM, team_size: "1.5" })).toMatch(/Team size/);
});

test("FastAPI error bodies become readable messages", () => {
  expect(messageOf({ detail: "email already registered" }, 409)).toBe("email already registered");
  expect(messageOf({ detail: [{ loc: ["body", "team_size"], msg: "too big" }] }, 422)).toBe(
    "team_size: too big",
  );
  expect(messageOf(null, 500)).toBe("request failed (500)");
});

test("login sends the token on later calls; a missing profile is null", async () => {
  const calls: [string, RequestInit | undefined][] = [];
  const fake = async (url: RequestInfo | URL, init?: RequestInit) => {
    calls.push([String(url), init]);
    if (String(url).endsWith("/auth/login")) return json(200, { access_token: "tok" });
    return json(404, { detail: "no profile yet" });
  };
  const api = new Api(null, fake as typeof fetch);
  expect(await api.login("a@b.test", "password1")).toBe("tok");
  expect(await api.getProfile()).toBeNull();
  const headers = calls[1][1]?.headers as Record<string, string>;
  expect(calls[1][0]).toBe("/api/profile");
  expect(headers.Authorization).toBe("Bearer tok");
});

test("profile page loads the saved profile and saves through the gateway", async () => {
  let saved: unknown = null;
  const fake = async (_url: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method === "PUT") {
      saved = JSON.parse(String(init.body));
      return json(200, { ...(saved as object), user_id: "u1", version: 2, updated_at: "now" });
    }
    const profile = toProfile(FORM);
    if (typeof profile === "string") throw new Error(profile);
    return json(200, {
      ...profile,
      user_id: "u1",
      version: 1,
      updated_at: "now",
    });
  };
  render(<ProfilePage api={new Api("tok", fake as typeof fetch)} />);
  await waitFor(() => expect(screen.getByDisplayValue("python, react")).toBeTruthy());
  fireEvent.change(screen.getByLabelText(/Team size/), { target: { value: "3" } });
  fireEvent.click(screen.getByText("Save profile"));
  await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Saved (version 2)."));
  expect((saved as { team_size: number }).team_size).toBe(3);
});
