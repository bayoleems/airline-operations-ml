import { useEffect, useState, type ReactNode } from "react";
import type { Criterion, Row, Status } from "./api";
import { GLOSSARY, type TermKey } from "./glossary";

export const STEPS = ["Decision", "Metric and baseline", "Data", "Model", "Tool", "Monitoring"] as const;

export const C = {
  model: "#5f8fd0",     // the model: muted airline blue
  baseline: "#4a5b78",  // today's method: dim slate
  actual: "#d9a650",    // what really happened: board amber
  bad: "#c4505a",       // problems only
  good: "#5fa883",
  band: "#5f8fd0",
  ref: "#3a4862",       // reference lines
  extra: ["#3a4862", "#6f7f9a", "#d9a650", "#5f8fd0"],
};

// ---------- formatting
export const gbp = (x: number) => `£${Math.round(x).toLocaleString("en-GB")}`;
export const gbp2 = (x: number) => `£${x.toFixed(2)}`;
export const pct = (x: number, d = 1) => `${(x * 100).toFixed(d)}%`;
export const num = (x: number, d = 0) => x.toLocaleString("en-GB", { maximumFractionDigits: d, minimumFractionDigits: d });
export const hourLabel = (iso: string) => {
  const t = new Date(iso);
  return t.toLocaleString("en-GB", { weekday: "short", day: "2-digit", hour: "2-digit", minute: "2-digit" });
};
export const shortTs = (iso: string) => {
  const t = new Date(iso);
  return `${t.toLocaleDateString("en-GB", { day: "2-digit", month: "short" })} ${String(t.getHours()).padStart(2, "0")}h`;
};

// ---------- data hook
export function useFetch<T>(fn: () => Promise<T>, deps: unknown[]): { data?: T; error?: string; loading: boolean } {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true });
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true }));
    fn().then(
      (data) => live && setState({ data, loading: false }),
      (e: Error) => live && setState({ error: e.message, loading: false }),
    );
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return state;
}

export function Loading({ error }: { error?: string }) {
  if (error) return <div className="error">Couldn't load from the API: {error}. Is <code>uvicorn api.server:app --port 8008</code> running from the repository root?</div>;
  return <div className="loading">Loading…</div>;
}

// ---------- layout pieces
export function CaseTabs({ tab, setTab }: { tab: number; setTab: (i: number) => void }) {
  return (
    <div className="tabs" role="tablist">
      {STEPS.map((s, i) => (
        <button key={s} role="tab" aria-selected={tab === i} className={tab === i ? "active" : ""} onClick={() => setTab(i)}>
          <span className="tab-num">{i + 1}</span>{s}
        </button>
      ))}
    </div>
  );
}

export const Answer = ({ children }: { children: ReactNode }) => <div className="answer">{children}</div>;

export function Metric({ label, value, delta, tone }: { label: string; value: ReactNode; delta?: ReactNode; tone?: "good" | "bad" }) {
  return (
    <div className="card metric">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {delta !== undefined && <div className={`delta ${tone ?? ""}`}>{delta}</div>}
    </div>
  );
}

export function ChartCard({ title, children, caption, height = 300 }: { title: string; children: ReactNode; caption?: ReactNode; height?: number }) {
  return (
    <div className="card">
      <div className="chart-title">{title}</div>
      <div style={{ width: "100%", height }}>{children}</div>
      {caption && <div className="caption">{caption}</div>}
    </div>
  );
}

type Fmt = (v: unknown, row: Row) => ReactNode;
export interface Col { key: string; label?: string; fmt?: Fmt; num?: boolean }

export function Table({ rows, cols }: { rows: Row[] | object[]; cols?: Col[] }) {
  const rs = rows as Row[];
  const columns: Col[] = cols ?? (rs[0] ? Object.keys(rs[0]).map((k) => ({ key: k, num: typeof rs[0][k] === "number" })) : []);
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{columns.map((c) => <th key={c.key} className={c.num ? "num" : ""}>{c.label ?? c.key}</th>)}</tr>
        </thead>
        <tbody>
          {rs.map((r, i) => (
            <tr key={i}>
              {columns.map((c) => {
                const v = r[c.key];
                const out = c.fmt ? c.fmt(v, r) : typeof v === "number" ? (Number.isInteger(v) ? num(v) : num(v, 3)) : String(v ?? "");
                return <td key={c.key} className={c.num ? "num" : ""}>{out}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const PILL = { ok: "OK", watch: "Watch", action: "Action", na: "n/a" } as const;
export const Pill = ({ s }: { s: keyof typeof PILL }) => <span className={`pill ${s}`}>{PILL[s]}</span>;

export function Criteria({ rows }: { rows: Criterion[] }) {
  return (
    <Table
      rows={rows}
      cols={[
        { key: "check", label: "Check" },
        { key: "threshold", label: "Trigger and action" },
        { key: "now", label: "Now" },
        { key: "status", label: "Status", fmt: (v) => <Pill s={v as keyof typeof PILL} /> },
      ]}
    />
  );
}

export function Slider({ label, value, min, max, step = 1, onChange, fmt }: {
  label: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void; fmt?: (v: number) => string;
}) {
  return (
    <label className="field">
      <span>{label}<b>{fmt ? fmt(value) : value}</b></span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

export function Select<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: { value: T; label: string }[]; onChange: (v: T) => void;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value as T)}>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );
}

export function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="toggle">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /> {label}
    </label>
  );
}

export function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

// ---------- plain-English definitions on hover
export function Term({ k, children }: { k: TermKey; children?: ReactNode }) {
  const e = GLOSSARY[k];
  const [flip, setFlip] = useState(false);
  // open the tooltip leftwards when there isn't room on the right
  const place = (el: HTMLElement) => setFlip(el.getBoundingClientRect().left + 300 > window.innerWidth);
  return (
    <span className={`term${flip ? " flip" : ""}`} tabIndex={0}
      onMouseEnter={(ev) => place(ev.currentTarget)} onFocus={(ev) => place(ev.currentTarget)}>
      {children ?? e.term}
      <span className="tip" role="tooltip">
        <b>{e.term}</b>
        {e.plain}
        {e.example && <i>e.g. {e.example}</i>}
      </span>
    </span>
  );
}

// ---------- the three things that matter, shown above every case
export function AtAGlance({ decision, result, health, onOpenTool }: {
  decision: ReactNode;
  result: { headline: ReactNode; detail: ReactNode };
  health: { status: Status; headline: ReactNode; detail: ReactNode };
  onOpenTool: () => void;
}) {
  return (
    <div className="glance">
      <div>
        <div className="glance-label">The decision</div>
        <div className="glance-text">{decision}</div>
        <button className="link-btn" onClick={onOpenTool}>Open the tool</button>
      </div>
      <div>
        <div className="glance-label">Result vs today</div>
        <div className="glance-big">{result.headline}</div>
        <div className="glance-text muted">{result.detail}</div>
      </div>
      <div className={`health-${health.status}`}>
        <div className="glance-label">Model health now <Pill s={health.status} /></div>
        <div className="glance-big">{health.headline}</div>
        <div className="glance-text muted">{health.detail}</div>
      </div>
    </div>
  );
}

export function Details({ summary, children }: { summary: string; children: ReactNode }) {
  return (
    <details className="more">
      <summary>{summary}</summary>
      <div style={{ marginTop: 10 }}>{children}</div>
    </details>
  );
}

const ORDER: Status[] = ["action", "watch", "ok", "na"];
export const worst = (rows: Criterion[]): Status =>
  ORDER.find((s) => rows.some((r) => r.status === s)) ?? "na";

// Keep the open tab in the URL (#/case/tab) so a specific screen can be linked to.
export function useTabRoute(page: string): [number, (i: number) => void] {
  const [tab, setTab] = useState(() => {
    const m = window.location.hash.match(/^#\/[a-z-]+\/(\d)/);
    const n = m ? Number(m[1]) - 1 : 0;
    return n >= 0 && n < STEPS.length ? n : 0;
  });
  useEffect(() => {
    window.history.replaceState(null, "", `#/${page}/${tab + 1}`);
  }, [page, tab]);
  return [tab, setTab];
}
