import { useEffect, useMemo, useState } from "react";
import { httpTransport } from "./api/client";
import { createApi, type Api } from "./api/endpoints";
import type { Agent, Meta } from "./api/types";
import { ErrorNote, Loading } from "./components/ui";
import snapshot from "./demo/snapshot.json";
import { demoTransport, type Snapshot } from "./demo/transport";
import { AppContext } from "./lib/context";
import { asApiError, useRoute } from "./lib/hooks";
import { dateTime, label } from "./lib/format";
import { AnalyticsPage } from "./pages/Analytics";
import { Approvals } from "./pages/Approvals";
import { Dashboard } from "./pages/Dashboard";
import { Inbox } from "./pages/Inbox";
import { Knowledge } from "./pages/Knowledge";
import { Login } from "./pages/Login";
import { Rules } from "./pages/Rules";
import { SettingsPage } from "./pages/Settings";
import type { ApiError } from "./api/client";

export const NAV = [
  ["dashboard", "Dashboard"], ["inbox", "Support Inbox"], ["knowledge", "Knowledge Base"], ["rules", "Automation Rules"],
  ["approvals", "Approval Center"], ["analytics", "Analytics"], ["settings", "Settings"],
] as const;
const DEFAULT_URL = "http://127.0.0.1:8000";

// Per-tab convenience only; storage can be unavailable.
const store = {
  get: (k: string) => { try { return sessionStorage.getItem(k); } catch { return null; } },
  set: (k: string, v: string | null) => { try { v === null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, v); } catch { /* ignore */ } },
};

export function App() {
  const [apiUrl, setApiUrl] = useState(() => store.get("sf.url") ?? DEFAULT_URL);
  const [token, setToken] = useState(() => store.get("sf.token"));
  const [demo, setDemo] = useState(false);
  const [expired, setExpired] = useState<string | null>(null);
  const [identity, setIdentity] = useState<{ api: Api; agent: Agent; meta: Meta } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [attempt, setAttempt] = useState(0);
  const route = useRoute();

  const signOut = (message: string | null = null) => {
    store.set("sf.token", null); setToken(null); setDemo(false); setIdentity(null); setError(null); setExpired(message);
  };
  const api = useMemo(
    () => demo
      ? createApi(demoTransport(snapshot as unknown as Snapshot))
      : createApi(httpTransport(apiUrl, () => token, () => signOut("Your session ended. Please sign in again."))),
    [demo, apiUrl, token],
  );

  useEffect(() => {
    if (!demo && !token) return;
    let live = true;
    setError(null);
    Promise.all([api.me(), api.meta()])
      .then(([agent, meta]) => { if (live) setIdentity({ api, agent, meta }); })
      .catch((e) => { if (live) setError(asApiError(e)); });
    return () => { live = false; };
  }, [api, attempt]);

  if (!demo && !token) {
    return (
      <Login apiUrl={apiUrl} message={expired}
        onLogin={async (url, email, password) => {
          const session = await createApi(httpTransport(url, () => null, () => {})).login(email, password);
          store.set("sf.url", url); store.set("sf.token", session.access_token);
          setExpired(null); setApiUrl(url); setToken(session.access_token); window.location.hash = "#/dashboard";
        }}
        onDemo={() => { setExpired(null); setDemo(true); window.location.hash = "#/dashboard"; }} />
    );
  }
  if (!identity || identity.api !== api) {
    return (
      <main className="login"><div className="card">
        {error ? <><ErrorNote error={error} onRetry={() => setAttempt(attempt + 1)} /><button type="button" className="btn" onClick={() => signOut()}>Back to sign in</button></> : <Loading what="workspace" />}
      </div></main>
    );
  }
  const page = NAV.some(([key]) => key === route.page) ? route.page : "dashboard";
  return (
    <AppContext.Provider value={identity}>
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>Skip to content</a>
      <div className="shell">
        <nav className="sidebar" aria-label="Main">
          <div className="brand">SupportFlow</div>
          <ul>{NAV.map(([key, text]) => <li key={key}><a href={`#/${key}`} aria-current={page === key ? "page" : undefined}>{text}</a></li>)}</ul>
          <div className="who">
            <div>{identity.agent.name}</div>
            <div className="muted">{label(identity.agent.role)}</div>
            <button type="button" className="btn" onClick={() => signOut()}>{demo ? "Exit demo" : "Sign out"}</button>
          </div>
        </nav>
        <div className="content">
          {demo
            ? <div className="banner banner-demo" role="status">DEMO DATA · read-only snapshot captured {dateTime((snapshot as unknown as Snapshot).captured_at)} · not connected to any server</div>
            : <div className="banner">Mock AI and simulated delivery: no message reaches a real customer.</div>}
          <main id="main" tabIndex={-1}>
            {page === "dashboard" && <Dashboard />}
            {page === "inbox" && <Inbox id={route.id} />}
            {page === "knowledge" && <Knowledge id={route.id} />}
            {page === "rules" && <Rules />}
            {page === "approvals" && <Approvals />}
            {page === "analytics" && <AnalyticsPage />}
            {page === "settings" && <SettingsPage apiUrl={apiUrl} />}
          </main>
        </div>
      </div>
    </AppContext.Provider>
  );
}
