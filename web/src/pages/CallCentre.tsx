import { useEffect, useState } from "react";
import {
  Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, LineChart, ReferenceArea, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { get, post, type DisruptionReplay, type CallCentreSummary, type WhatIfResult, type WhatIfInput } from "../api";
import {
  Answer, AtAGlance, C, CaseTabs, ChartCard, Criteria, Details, Loading, Metric, Select, Slider, Table, Term, gbp, hourLabel, num, pct,
  shortTs, useDebounced, useFetch, useTabRoute, worst,
} from "../components";

export default function CallCentre() {
  const [tab, setTab] = useTabRoute("call-centre");
  const { data: s, error } = useFetch(() => get<CallCentreSummary>("/api/call-centre/summary"), []);
  return (
    <>
      <h1>Call Centre Staffing Forecast</h1>
      <p className="subtitle">Forecasts call volumes when flights are disrupted, and says how many agents to put on the phones each hour.</p>
      {s && <Glance s={s} openTool={() => setTab(4)} />}
      <CaseTabs tab={tab} setTab={setTab} />
      {!s ? <Loading error={error} /> : (
        <>
          {tab === 0 && <Decision />}
          {tab === 1 && <MetricTab s={s} />}
          {tab === 2 && <DataTab s={s} />}
          {tab === 3 && <ModelTab s={s} />}
          {tab === 4 && <Tool s={s} />}
          {tab === 5 && <Monitor s={s} />}
        </>
      )}
    </>
  );
}

function Glance({ s, openTool }: { s: CallCentreSummary; openTool: () => void }) {
  const a = s.acc_test;
  const by = Object.fromEntries(s.staffing.map((r) => [r.policy, r]));
  const b = by["Baseline (last week)"], p90 = by["Model P90"];
  const lastBias = [...s.monthly].reverse().find((m) => m.bias_pct_disrupted != null)?.bias_pct_disrupted ?? 0;
  return (
    <AtAGlance
      decision={<>How many agents to put on the phones each hour for the next 6–48 hours when flights are being cancelled.</>}
      result={{
        headline: <>{pct(a.wape_model_disrupted, 0)} vs {pct(a.wape_baseline_disrupted, 0)} error</>,
        detail: <>on disrupted hours (<Term k="wape">WAPE</Term>). Staffing to the <Term k="quantile">P90 forecast</Term> hits
          <Term k="servicelevel"> service level</Term> in {p90["disrupted_hours_meeting_SL_%"].toFixed(0)}% of disrupted hours vs
          {" "}{b["disrupted_hours_meeting_SL_%"].toFixed(0)}% today, for {pct(p90.cost_gbp / b.cost_gbp - 1, 0)} more agent cost.</>,
      }}
      health={{
        status: worst(s.criteria),
        headline: `Over-forecasting surges by ${lastBias > 0 ? "+" : ""}${lastBias.toFixed(0)}%`,
        detail: <>App self-rebooking launched 15 Sep, so fewer people phone (<Term k="structuralbreak">structural break</Term>).
          Fall back to the baseline for disruptions and retrain.</>,
      }}
      onOpenTool={openTool}
    />
  );
}

function Decision() {
  return (
    <>
      <Answer>
        The decision is <b>how many agents to have on the phones each hour for the next 6–48 hours</b> (a <Term k="wfm">WFM</Term> call): whether to call in overtime,
        activate the outsourced partner's surge capacity, cancel training, or switch on an IVR message and callback. When Ops Control
        cancels flights, call demand jumps within hours. A forecast that only knows last week misses that completely.
      </Answer>
      <p><b>Who decides:</b> the Workforce Management (WFM) duty manager, every few hours during disruption, plus the daily roster call for tomorrow.</p>
      <h2>Levers and lead times</h2>
      <Table rows={[
        { lever: "Cancel training / meetings (lower shrinkage)", lead: "minutes", cost: "low" },
        { lever: "Overtime for existing agents", lead: "2 to 6 hours", cost: "1.5 times the normal rate" },
        { lever: "Outsourced partner surge", lead: "12–24 h", cost: "contracted premium" },
        { lever: "IVR deflection to app self-service rebooking", lead: "minutes", cost: "lower experience" },
      ]} cols={[{ key: "lever", label: "Lever" }, { key: "lead", label: "Lead time" }, { key: "cost", label: "Cost" }]} />
      <p style={{ marginTop: 14 }}><b>Why it matters:</b> on a big disruption day, unanswered calls become complaints, social media escalation
        and compensation claims, at the moment customers most need help.</p>
    </>
  );
}

function MetricTab({ s }: { s: CallCentreSummary }) {
  const a = s.acc_test;
  const by = Object.fromEntries(s.staffing.map((r) => [r.policy, r]));
  const b = by["Baseline (last week)"], p50 = by["Model P50"], p90 = by["Model P90"];
  return (
    <>
      <Answer>
        Forecast metric: <b><Term k="wape">WAPE</Term> on disrupted hours</b> (that's where the money is), with
        <Term k="coverage"> interval coverage</Term> because we staff to a <Term k="quantile">quantile</Term>. Business metric:
        <b> % of hours meeting <Term k="servicelevel">service level</Term></b> ({pct(s.params.sl_target, 0)} answered in
        {" "}{s.params.sl_seconds}s) and calls waiting too long, per £ of agent cost. Baseline: <Term k="seasonalnaive">same hour last week</Term>.
      </Answer>
      <div className="grid g4 metrics">
        <Metric label="WAPE all hours: baseline" value={pct(a.wape_baseline)} />
        <Metric label="WAPE all hours: model" value={pct(a.wape_model)} delta={`${((a.wape_model - a.wape_baseline) * 100).toFixed(1)}pp`} tone="good" />
        <Metric label="WAPE disrupted hours: baseline" value={pct(a.wape_baseline_disrupted)} />
        <Metric label="WAPE disrupted hours: model" value={pct(a.wape_model_disrupted)} delta={`${((a.wape_model_disrupted - a.wape_baseline_disrupted) * 100).toFixed(1)}pp`} tone="good" />
      </div>
      <h2>Staffing simulation, test period</h2>
      <p className="caption" style={{ marginTop: -4, marginBottom: 8 }}>
        Erlang C, {pct(s.params.sl_target, 0)} in {s.params.sl_seconds}s, {pct(s.params.shrinkage, 0)} shrinkage, {gbp(s.params.cost_per_agent_hour)}/agent-hour.
      </p>
      <Table rows={s.staffing} cols={[
        { key: "policy", label: "Staff to" },
        { key: "agent_hours", label: "Rostered agent-hours", num: true },
        { key: "cost_gbp", label: "Cost", num: true, fmt: (v) => gbp(v as number) },
        { key: "hours_meeting_SL_%", label: "% hours SL met", num: true, fmt: (v) => `${(v as number).toFixed(0)}%` },
        { key: "disrupted_hours_meeting_SL_%", label: "% disrupted hours SL met", num: true, fmt: (v) => `${(v as number).toFixed(0)}%` },
        { key: "calls_waiting_over_60s", label: "Calls waiting >60s", num: true },
        { key: "calls_waiting_over_60s_disrupted", label: "…in disruption", num: true },
      ]} />
      <h2>How to read this</h2>
      <ul>
        <li>Staffing to the <b>baseline</b> meets service level in only <b>{b["disrupted_hours_meeting_SL_%"].toFixed(0)}%</b> of disrupted hours.</li>
        <li>Staffing to the <b>model's P50</b> fixes the bias during disruption ({p50["disrupted_hours_meeting_SL_%"].toFixed(0)}%) for almost the same cost.</li>
        <li>Staffing to the <b>P90</b> meets SL in {p90["hours_meeting_SL_%"].toFixed(0)}% of hours for +{pct(p90.cost_gbp / b.cost_gbp - 1, 0)} cost.
          <b> Which quantile to staff to is a business choice</b> (cost vs service), and a good thing to say out loud.</li>
      </ul>
    </>
  );
}

function DataTab({ s }: { s: CallCentreSummary }) {
  return (
    <>
      <Answer>
        Hourly series of inbound calls (from the telephony ACD) joined to the <b>operational plan</b>: scheduled passengers, and
        <b> passengers on cancelled flights, timestamped when the cancellation was announced</b>. That join is the most important
        feature. Plus calendar, bank holidays, and handle time per hour.
      </Answer>
      <Table rows={[
        { source: "Telephony / ACD", fields: "calls offered, handled, abandoned, handle time per hour", note: "target = calls offered, not handled (handled is capped by staffing)" },
        { source: "Ops Control (OCC)", fields: "cancellations, pax affected, announcement time", note: "use announcement time to avoid leakage" },
        { source: "Schedule", fields: "scheduled pax per day", note: "growth and seasonality" },
        { source: "Calendar", fields: "hour, weekday, month, bank holidays", note: "" },
        { source: "Event tags", fields: "IT outage, ATC strike, weather", note: "IT outages take longer per call" },
      ]} cols={[{ key: "source", label: "Source" }, { key: "fields", label: "Fields" }, { key: "note", label: "Note" }]} />
      <p style={{ marginTop: 14 }}>
        <b>Engineered features:</b> cancelled pax in the last 0–6h, 6–24h and 24–48h (calls lag cancellations and decay over about two
        days), cancellations announced for the next 12h, last week's same hour, and <b>whether last week's same hour was itself
        disrupted</b>, so the model knows when to ignore it.
      </p>
      <p><b>Split:</b> train to Feb 2026 ({num(s.n.train)} hours), test Mar to mid-Sep 2026 ({num(s.n.test)}), live mid-Sep to Nov 2026
        ({num(s.n.live)}). {s.n.events} disruption events in total.</p>
      <Details summary="Show sample rows (synthetic)"><Table rows={s.sample} /></Details>
    </>
  );
}

function ModelTab({ s }: { s: CallCentreSummary }) {
  const a = s.acc_test;
  return (
    <>
      <Answer>
        Gradient-boosted regressors with a Poisson loss for expected calls, and quantile loss for P10/P90. The model learns the
        normal shape from calendar features and the surge from cancellation windows. <Term k="erlangc">Erlang C</Term> then converts
        calls and <Term k="aht">handle time</Term> into agents. Compare against seasonal naive and a simple "normal volume plus calls per cancelled passenger" model first.
      </Answer>
      <div className="grid g3">
        <Metric label="P10–P90 coverage (target 80%)" value={pct(a.p10_p90_coverage, 0)} />
        <Metric label="Disrupted share of test hours" value={pct(a.disrupted_share_of_hours, 0)} />
        <Metric label="Error reduction on disrupted hours" value={pct(1 - a.wape_model_disrupted / a.wape_baseline_disrupted, 0)} />
      </div>
      <h2>Key points</h2>
      <ul>
        <li><b>Why the baseline breaks:</b> "same hour last week" is blind to <i>this</i> week's cancellations, and it <b>replays last
          week's disruption</b> as if it would repeat. Both errors show up in the event replay in tab 5.</li>
        <li><b>Erlang C in one line:</b> with λ calls/hour and handle time h, traffic A = λh/3600 Erlangs. Find the smallest N agents
          whose probability of answering within {s.params.sl_seconds}s is at least {pct(s.params.sl_target, 0)}, then divide by (1 − shrinkage).</li>
        <li><b>Under-coverage ({pct(a.p10_p90_coverage, 0)} vs 80%)</b> means the interval is too narrow. Fix it with conformal
          calibration on recent residuals before relying on the P90 for staffing.</li>
      </ul>
    </>
  );
}

function Tool({ s }: { s: CallCentreSummary }) {
  const [mode, setMode] = useState<"whatif" | "replay">("whatif");
  return (
    <>
      <Answer>
        The WFM duty manager gets two screens. <b>What-if:</b> when Ops Control is <i>about to</i> cancel flights, enter the
        passengers affected and see how many extra agents to call in, and when. <b>Event replay:</b> forecast with an uncertainty
        band and the agent gap per hour.
      </Answer>
      <div className="seg">
        <button className={mode === "whatif" ? "active" : ""} onClick={() => setMode("whatif")}>What-if: planned cancellations</button>
        <button className={mode === "replay" ? "active" : ""} onClick={() => setMode("replay")}>Replay a past disruption</button>
      </div>
      {mode === "whatif" ? <WhatIf /> : <Replay s={s} />}
    </>
  );
}

function WhatIf() {
  const [w, setW] = useState<WhatIfInput>({ date: "2026-07-06", hour: 8, pax: 20000, spread: 4, aht_mult: 1.5 });
  const set = <K extends keyof WhatIfInput>(k: K, v: WhatIfInput[K]) => setW((o) => ({ ...o, [k]: v }));
  const dw = useDebounced(w, 250);
  const { data: r, error } = useFetch(() => post<WhatIfResult>("/api/call-centre/whatif", dw), [JSON.stringify(dw)]);
  const [last, setLast] = useState<WhatIfResult>();
  useEffect(() => { if (r) setLast(r); }, [r]);
  const d = r ?? last;

  return (
    <>
      <div className="grid g4" style={{ alignItems: "end" }}>
        <label className="field"><span>Start date</span>
          <input type="date" value={w.date} min="2026-03-05" max="2026-11-25" onChange={(e) => e.target.value && set("date", e.target.value)} /></label>
        <Slider label="Announcement hour" value={w.hour} min={0} max={23} onChange={(v) => set("hour", v)} fmt={(v) => `${String(v).padStart(2, "0")}:00`} />
        <Slider label="Passengers on cancelled flights" value={w.pax} min={0} max={60000} step={1000} onChange={(v) => set("pax", v)} fmt={(v) => num(v)} />
        <Slider label="Cancellations rolled out over" value={w.spread} min={1} max={12} onChange={(v) => set("spread", v)} fmt={(v) => `${v}h`} />
      </div>
      <Slider label="Handle-time multiplier while disrupted (rebooking calls are longer)" value={w.aht_mult} min={1} max={2} step={0.1}
        onChange={(v) => set("aht_mult", v)} fmt={(v) => `${v.toFixed(1)} times`} />
      {error && !r && <Loading error={error} />}
      {!d ? <Loading /> : (
        <>
          <div className="reco">
            <div className="reco-label">Recommendation</div>
            {d.first_gap && d.peak_gap_at ? (
              <>Call in overtime from <b>{hourLabel(d.first_gap)}</b>. The gap peaks at <b>{num(d.peak_extra_agents)} extra agents</b> around
                {" "}<b>{hourLabel(d.peak_gap_at)}</b>. If it lasts beyond 12 hours, request the partner's surge team, and switch on the
                phone message pointing customers to app self-rebooking.</>
            ) : <>No extra agents needed: the normal roster covers this.</>}
          </div>
          <div className="grid g4 metrics">
            <Metric label="Extra calls expected (48h)" value={num(d.extra_calls)} />
            <Metric label="Peak calls / hour" value={num(d.peak_calls)} delta={`vs ${num(d.peak_calls_normal)} normal`} />
            <Metric label="Peak extra agents needed" value={num(d.peak_extra_agents)} />
            <Metric label="Extra agent-hours (rostered)" value={num(d.extra_rostered_hours)} delta={`≈ ${gbp(d.overtime_cost)} at overtime`} />
          </div>
          <div className="grid g2" style={{ marginTop: 14 }}>
            <ChartCard title="Calls per hour, next 48h">
              <ResponsiveContainer>
                <LineChart data={d.series} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="ts" tickFormatter={shortTs} minTickGap={40} />
                  <YAxis />
                  <Tooltip labelFormatter={(l) => hourLabel(l as string)} formatter={(v: number) => num(v)} />
                  <Legend />
                  <Line isAnimationActive={false} dataKey="calls_normal" name="normal forecast" stroke={C.baseline} dot={false} strokeWidth={2} />
                  <Line isAnimationActive={false} dataKey="calls_scenario" name="with cancellations" stroke={C.model} dot={false} strokeWidth={3} />
                  <Line isAnimationActive={false} dataKey="p90_scenario" name="P90 with cancellations" stroke={C.model} strokeDasharray="4 4" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </ChartCard>
            <ChartCard title="Agents on phones per hour">
              <ResponsiveContainer>
                <BarChart data={d.series} margin={{ top: 8, right: 16, bottom: 8, left: 0 }} barCategoryGap={1}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="ts" tickFormatter={shortTs} minTickGap={40} />
                  <YAxis />
                  <Tooltip labelFormatter={(l) => hourLabel(l as string)} />
                  <Legend />
                  <Bar isAnimationActive={false} dataKey="agents_normal" name="planned (normal)" stackId="a" fill={C.baseline} />
                  <Bar isAnimationActive={false} dataKey="extra_agents" name="extra needed" stackId="a" fill={C.bad} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
          </div>
        </>
      )}
    </>
  );
}

function Replay({ s }: { s: CallCentreSummary }) {
  const [id, setId] = useState<string>(String(s.events[0]?.id ?? 0));
  const { data: e, error } = useFetch(() => get<DisruptionReplay>(`/api/call-centre/event/${id}`), [id]);
  const data = e?.series.map((r) => ({ ...r, band: [r.p10, r.p90] as [number, number], cancel_scaled: r.cancel_pax / 20 }));
  return (
    <>
      <Select label="Disruption event" value={id} options={s.events.map((x) => ({ value: String(x.id), label: x.label }))} onChange={setId} />
      {!e || !data ? <Loading error={error} /> : (
        <>
          <ChartCard title="Calls per hour around the event" height={380}>
            <ResponsiveContainer>
              <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="ts" tickFormatter={shortTs} minTickGap={50} />
                <YAxis />
                <Tooltip labelFormatter={(l) => hourLabel(l as string)}
                  formatter={(v: number | number[]) => (Array.isArray(v) ? `${num(v[0])}–${num(v[1])}` : num(v))} />
                <Legend />
                <Area isAnimationActive={false} dataKey="band" name="model P10–P90" fill={C.band} fillOpacity={0.18} stroke="none" />
                <Bar isAnimationActive={false} dataKey="cancel_scaled" name="cancelled pax ÷ 20" fill={C.bad} fillOpacity={0.35} />
                <Line isAnimationActive={false} dataKey="calls" name="actual" stroke={C.actual} strokeWidth={3} dot={false} />
                <Line isAnimationActive={false} dataKey="model" name="model" stroke={C.model} strokeWidth={2} dot={false} />
                <Line isAnimationActive={false} dataKey="baseline" name="baseline (last week)" stroke={C.baseline} strokeDasharray="4 4" dot={false} />
                <ReferenceLine x={e.start} stroke={C.bad} strokeDasharray="5 5" />
              </ComposedChart>
            </ResponsiveContainer>
          </ChartCard>
          <div style={{ marginTop: 14 }}>
            <ChartCard title="Agents on phones" caption={`Agent-hours short over this window: baseline ${num(e.short_baseline)}, model ${num(e.short_model)}.`}>
              <ResponsiveContainer>
                <LineChart data={data} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="ts" tickFormatter={shortTs} minTickGap={50} />
                  <YAxis />
                  <Tooltip labelFormatter={(l) => hourLabel(l as string)} />
                  <Legend />
                  <Line isAnimationActive={false} dataKey="need_actual" name="needed (hindsight)" stroke={C.actual} strokeWidth={3} dot={false} />
                  <Line isAnimationActive={false} dataKey="need_model" name="staffed from model P90" stroke={C.model} strokeWidth={2} dot={false} />
                  <Line isAnimationActive={false} dataKey="need_baseline" name="staffed from baseline" stroke={C.baseline} strokeDasharray="4 4" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </ChartCard>
          </div>
        </>
      )}
    </>
  );
}

function Monitor({ s }: { s: CallCentreSummary }) {
  const bias = s.monthly.map((m) => ({ ...m, bias: m.bias_pct_disrupted ?? 0 }));
  return (
    <>
      <Answer>
        Track WAPE and bias <b>separately for disrupted hours</b> (rare, and they matter most), interval coverage, and the
        service-level outcome. Watch for <b><Term k="structuralbreak">structural breaks</Term></b>: a new self-service rebooking flow, IVR or partner changes calls per
        disrupted passenger, and the model will over-staff until it's retrained.
      </Answer>
      <div className="callout warn">
        <b>What's wrong right now:</b> since app self-rebooking launched, fewer disrupted passengers phone in. The model still expects
        the old surge, so it <b>over-forecasts</b>, and on disrupted hours it's now worse than the simple baseline.
        <br /><b>Action:</b> use the baseline for disruptions, retrain on post-launch events, and shadow-run before switching back.
      </div>
      <div className="grid g2">
        <ChartCard title="Monthly WAPE (all hours)">
          <ResponsiveContainer>
            <LineChart data={s.monthly} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="ym" />
              <YAxis tickFormatter={(v) => pct(v, 0)} />
              <Tooltip formatter={(v: number) => pct(v)} />
              <Legend />
              <Line isAnimationActive={false} dataKey="wape_baseline" name="baseline WAPE" stroke={C.baseline} strokeDasharray="4 4" />
              <Line isAnimationActive={false} dataKey="wape_model" name="model WAPE" stroke={C.model} strokeWidth={3} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
        <ChartCard title="Forecast bias on disrupted hours (%)" caption="Green band: ±10% tolerance. Shaded: after self-service rebooking launched.">
          <ResponsiveContainer>
            <BarChart data={bias} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="ym" />
              <YAxis unit="%" />
              <Tooltip formatter={(v: number) => `${v.toFixed(1)}%`} />
              <ReferenceArea y1={-10} y2={10} fill={C.good} fillOpacity={0.1} ifOverflow="hidden" />
              <ReferenceArea x1="2026-09" x2="2026-11" fill={C.bad} fillOpacity={0.08} />
              <ReferenceLine y={0} stroke={C.ref} />
              <Bar isAnimationActive={false} dataKey="bias" name="bias %">
                {bias.map((m) => <Cell key={m.ym} fill={Math.abs(m.bias) > 10 ? C.bad : C.model} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>
      <h2>Retirement / retrain criteria, with live status</h2>
      <Criteria rows={s.criteria} />
    </>
  );
}
