import { useMemo, useState } from "react";
import { Api } from "./api";
import { appConfig } from "./config";
import { AuthPage } from "./pages/AuthPage";
import { ProfilePage } from "./pages/ProfilePage";

const TOKEN_KEY = "gonogo.token"; // sessionStorage: gone when the tab closes

export function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(TOKEN_KEY));
  const api = useMemo(() => new Api(token), [token]);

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
        {token && <button onClick={logOut}>Log out</button>}
      </header>
      {token ? <ProfilePage api={api} /> : <AuthPage api={api} onLoggedIn={loggedIn} />}
      <footer>
        <small>API: {appConfig().apiBaseUrl}</small>
      </footer>
    </main>
  );
}
