import { useState } from "react";
import { ErrorNote, Field, Notice } from "../components/ui";
import { useAction } from "../lib/hooks";

export function Login({ apiUrl, message, onLogin, onDemo }: {
  apiUrl: string; message: string | null;
  onLogin: (url: string, email: string, password: string) => Promise<void>; onDemo: () => void;
}) {
  const [url, setUrl] = useState(apiUrl);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const action = useAction();
  return (
    <main className="login">
      <form className="card" onSubmit={(e) => { e.preventDefault(); void action.run(() => onLogin(url.trim(), email.trim(), password)); }}>
        <h1>SupportFlow</h1>
        <p className="muted">Customer support automation. Mock AI, simulated delivery.</p>
        <Notice>{message}</Notice>
        <Field label="Email">{(f) => <input id={f} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
        <Field label="Password">{(f) => <input id={f} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
        <Field label="API address">{(f) => <input id={f} type="url" required value={url} onChange={(e) => setUrl(e.target.value)} />}</Field>
        <ErrorNote error={action.error} />
        <button type="submit" className="btn btn-primary" disabled={action.busy || !email || !password}>{action.busy ? "Signing in…" : "Sign in"}</button>
        <hr />
        <button type="button" className="btn" onClick={onDemo}>Open read-only demo (no server)</button>
        <p className="hint">The demo shows a saved snapshot of synthetic data. It cannot save anything.</p>
      </form>
    </main>
  );
}
