import { useMemo, useState } from "react";
import { Api, GatewayHistory } from "./api";
import { appConfig } from "./config";
import { AuthPage } from "./pages/AuthPage";
import { DiscoverPage } from "./pages/DiscoverPage";
import { HistoryPage } from "./pages/HistoryPage";
import { ProfilePage } from "./pages/ProfilePage";
import { ValidatePage } from "./pages/ValidatePage";

const TOKEN_KEY = "gonogo.token"; // sessionStorage: gone when the tab closes
type Page = "discover" | "validate" | "history" | "profile";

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

  return (
    <main>
      <header>
        <h1>gonogo-agents</h1>
        <p>Idea Generator with Go / No-Go</p>
        {token && (
          <nav>
            <button onClick={() => setPage("discover")}>Discover</button>
            <button onClick={() => setPage("validate")}>Validate</button>
            <button onClick={() => setPage("history")}>History</button>
            <button onClick={() => setPage("profile")}>Profile</button>
            <button onClick={logOut}>Log out</button>
          </nav>
        )}
      </header>
      {!token ? (
        <AuthPage api={api} onLoggedIn={loggedIn} />
      ) : page === "validate" ? (
        <ValidatePage ideas={runs} />
      ) : page === "history" ? (
        <HistoryPage history={runs} />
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
