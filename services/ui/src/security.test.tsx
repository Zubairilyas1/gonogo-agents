import { render, screen, waitFor } from "@testing-library/react";
import { Api, ApiError, isAuthError, setUnauthorizedHandler, type RunStatus, type RunsApi } from "./api";
import { isWebUrl } from "./components/VerdictCard";
import { DiscoverPage } from "./pages/DiscoverPage";

function status(code: number): Response {
  return new Response(JSON.stringify({ detail: "token expired" }), {
    status: code,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => setUnauthorizedHandler(null));

test("a 401 with a token logs out once; other errors do not (#109)", async () => {
  const handler = vi.fn();
  setUnauthorizedHandler(handler);
  const expired = new Api("old-token", (async () => status(401)) as typeof fetch);
  await expect(expired.getProfile()).rejects.toBeInstanceOf(ApiError);
  expect(handler).toHaveBeenCalledTimes(1);

  const serverError = new Api("token", (async () => status(500)) as typeof fetch);
  await expect(serverError.getProfile()).rejects.toBeInstanceOf(ApiError);
  const loginFailed = new Api(null, (async () => status(401)) as typeof fetch);
  await expect(loginFailed.login("a@b.test", "wrong-pass")).rejects.toBeInstanceOf(ApiError);
  expect(handler).toHaveBeenCalledTimes(1); // a wrong password is not a logout
});

test("auth errors are recognised", () => {
  expect(isAuthError(new ApiError(401, "x"))).toBe(true);
  expect(isAuthError(new ApiError(403, "x"))).toBe(true);
  expect(isAuthError(new ApiError(500, "x"))).toBe(false);
  expect(isAuthError(new Error("x"))).toBe(false);
});

test("polling stops after a 401 instead of retrying every 2 s", async () => {
  let polls = 0;
  const runs: RunsApi = {
    token: "old-token",
    discover: async () => ({ run_id: "run_1", state: "queued" }),
    getRun: async (): Promise<RunStatus> => {
      polls += 1;
      throw new ApiError(401, "token expired");
    },
    approve: async () => undefined,
    answer: async () => undefined,
  };
  render(<DiscoverPage runs={runs} stream={async () => undefined} pollMs={5} />);
  screen.getByText("Discover", { selector: "button" }).click();
  await waitFor(() => expect(polls).toBe(1));
  await new Promise((resolve) => setTimeout(resolve, 50)); // ten poll intervals
  expect(polls).toBe(1);
});

test("only http(s) evidence links are clickable", () => {
  expect(isWebUrl("https://news.ycombinator.com/item?id=1")).toBe(true);
  expect(isWebUrl("http://example.com")).toBe(true);
  expect(isWebUrl("javascript:alert(1)")).toBe(false);
  expect(isWebUrl("data:text/html,<script>alert(1)</script>")).toBe(false);
  expect(isWebUrl("not a url")).toBe(false);
});
