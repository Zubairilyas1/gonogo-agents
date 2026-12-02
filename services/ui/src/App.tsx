import { useMemo, useState } from "react";
import { Api, GatewayRuns } from "./api";
import { appConfig } from "./config";
import { AuthPage } from "./pages/AuthPage";
import { DiscoverPage } from "./pages/DiscoverPage";
import { ProfilePage } from "./pages/ProfilePage";

const TOKEN_KEY = "gonogo.token"; // sessionStorage: gone when the tab closes
type Page = "discover" | "profile";

export function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(TOKEN_KEY));
  const [page, setPage] = useState<Page>("discover");
  const api = useMemo(() => new Api(token), [token]);
  const runs = useMemo(() => new GatewayRuns(token), [token]);

  function loggedIn(value: string) {
    sessionStorage.setItem(TOKEN_KEY, value);
    setToken(value);
  }

  function logOut() {
    sessionStorage.removeItem(TOKEN_KEY);
    setToken(null);
  }

  return (
    <main>
      <header>
        <h1>gonogo-agents</h1>
        <p>Idea Generator with Go / No-Go</p>
        {token && (
          <nav>
            <button onClick={() => setPage("discover")}>Discover</button>
            <button onClick={() => setPage("profile")}>Profile</button>
            <button onClick={logOut}>Log out</button>
          </nav>
        )}
      </header>
      {!token ? (
        <AuthPage api={api} onLoggedIn={loggedIn} />
      ) : page === "profile" ? (
        <ProfilePage api={api} />
      ) : (
        <DiscoverPage runs={runs} />
      )}
      <footer>
        <small>API: {appConfig().apiBaseUrl}</small>
      </footer>
    </main>
  );
}
