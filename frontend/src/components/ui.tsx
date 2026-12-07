import { useId, type ReactNode } from "react";
import type { ApiError } from "../api/client";
import { isMockProvider, label, percent } from "../lib/format";

export function Card({ title, actions, children, className = "" }: { title?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          {title ? <h2>{title}</h2> : <span />}
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
      </div>
      <div className="row">{actions}</div>
    </header>
  );
}

const TONES: Record<string, string> = {
  urgent: "critical", critical: "critical", high: "serious", medium: "warning", low: "neutral",
  negative: "critical", neutral: "neutral", positive: "good",
  open: "info", in_progress: "info", waiting_for_customer: "warning", resolved: "good", closed: "neutral",
  pending: "warning", approved: "info", executing: "info", executed: "good", rejected: "critical", failed: "critical",
  superseded: "neutral", draft: "warning", submitted: "info", sent: "good", discarded: "neutral",
  published: "good", archived: "neutral", likely_duplicate: "serious", related: "info",
};
const ICONS: Record<string, string> = { critical: "▲▲", serious: "▲", warning: "●", good: "✓", info: "◆", neutral: "○" };

/** Status colour is always paired with an icon and a text label. */
export function Badge({ value, text, tone }: { value?: string | null; text?: string; tone?: string }) {
  const kind = tone ?? TONES[value ?? ""] ?? "neutral";
  return (
    <span className={`badge badge-${kind}`}>
      <span aria-hidden="true">{ICONS[kind]}</span> {text ?? label(value)}
    </span>
  );
}

export function ErrorNote({ error, onRetry }: { error: ApiError | null; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div className="alert alert-error" role="alert">
      <strong>{error.message}</strong>
      {error.details.length > 0 && <ul>{error.details.map((d) => <li key={d}>{d}</li>)}</ul>}
      {error.status === 409 && <p>The latest data has been reloaded.</p>}
      {onRetry && <button type="button" className="btn" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export const Notice = ({ children }: { children: ReactNode }) =>
  children ? <div className="alert alert-ok" role="status">{children}</div> : null;

export const Loading = ({ what = "data" }: { what?: string }) => (
  <div className="state" role="status" aria-live="polite"><span className="spinner" aria-hidden="true" /> Loading {what}…</div>
);
export const Empty = ({ children }: { children: ReactNode }) => <div className="state muted">{children}</div>;

export function Loaded<T>({ result, what, children }: {
  result: { data: T | null; error: ApiError | null; loading: boolean; reload: () => unknown };
  what?: string; children: (data: T) => ReactNode;
}) {
  if (result.error) return <ErrorNote error={result.error} onRetry={() => void result.reload()} />;
  if (result.data === null) return <Loading what={what} />;
  return <div aria-busy={result.loading}>{children(result.data)}</div>;
}

export function Field({ label: text, hint, children }: { label: string; hint?: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{text}</label>
      {children(id)}
      {hint && <small className="muted">{hint}</small>}
    </div>
  );
}

export function Select({ label: text, value, onChange, options, empty, disabled }: {
  label: string; value: string; onChange: (value: string) => void;
  options: readonly string[] | { value: string; label: string }[]; empty?: string; disabled?: boolean;
}) {
  return (
    <Field label={text}>
      {(id) => (
        <select id={id} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
          {empty !== undefined && <option value="">{empty}</option>}
          {options.map((o) => {
            const item = typeof o === "string" ? { value: o, label: label(o) } : o;
            return <option key={item.value} value={item.value}>{item.label}</option>;
          })}
        </select>
      )}
    </Field>
  );
}

export function Stat({ title, value, note, href }: { title: string; value: ReactNode; note?: string; href?: string }) {
  const body = (<><span className="stat-title">{title}</span><span className="stat-value">{value}</span>{note && <small className="muted">{note}</small>}</>);
  return href ? <a className="stat" href={href}>{body}</a> : <div className="stat">{body}</div>;
}

/** Single-series magnitude bars: one hue, every value written out. */
export function BarList({ title, data, empty = "No data yet." }: { title: string; data: Record<string, number>; empty?: string }) {
  const rows = Object.entries(data);
  const max = Math.max(1, ...rows.map(([, v]) => v));
  if (!rows.length || rows.every(([, v]) => v === 0)) return <Card title={title}><Empty>{empty}</Empty></Card>;
  return (
    <Card title={title}>
      <table className="bars">
        <caption className="sr-only">{title}</caption>
        <tbody>
          {rows.map(([key, value]) => (
            <tr key={key}>
              <th scope="row">{label(key)}</th>
              <td className="bar-cell" aria-hidden="true"><span className="bar" style={{ width: `${(value / max) * 100}%` }} title={`${label(key)}: ${value}`} /></td>
              <td className="num">{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

export function ProviderTag({ provider }: { provider: string }) {
  return isMockProvider(provider)
    ? <span className="tag-mock" title="Keyword rules and templates, not a trained model">Mock AI · deterministic ({provider})</span>
    : <span className="tag-mock">External provider: {provider}</span>;
}

export function Confidence({ value }: { value: number }) {
  return (
    <span className="confidence" title="Heuristic score, not a calibrated probability">
      <meter min={0} max={1} value={value} aria-label="Heuristic confidence" /> {percent(value)}
    </span>
  );
}
