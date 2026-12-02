/** Runtime settings from /config.js (written at container start, never baked into the build). */
export interface AppConfig {
  apiBaseUrl: string;
}

declare global {
  interface Window {
    __GONOGO_CONFIG__?: Partial<AppConfig>;
  }
}

export function appConfig(): AppConfig {
  const base = window.__GONOGO_CONFIG__?.apiBaseUrl ?? "/api";
  return { apiBaseUrl: base.replace(/\/+$/, "") };
}
