import { useEffect, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from "recharts";
import { get, type P1Flight, type P1FlightOption, type P1Summary } from "../api";
import {
  Answer, C, CaseTabs, ChartCard, Criteria, Loading, Metric, Select, Table, Toggle, gbp, num, pct, useDebounced, useFetch,
} from "../components";

export default function NoShow() {
  const [tab, setTab] = useState(0);
  const { data: s, error } = useFetch(() => get<P1Summary>("/api/p1/summary"), []);

  return (
    <>
      <h1>No-show prediction → overbooking levels</h1>
      <p className="subtitle">How would you build a no-show model to set overbooking for British Airways?</p>
      <CaseTabs tab={tab} setTab={setTab} />
      {!s ? <Loading error={error} /> : (
        <>
          {tab === 0 && <Decision s={s} />}
          {tab === 1 && <MetricTab s={s} />}
          {tab === 2 && <DataTab s={s} />}
          {tab === 3 && <ModelTab s={s} />}
          {tab === 4 && <Tool />}
          {tab === 5 && <Monitor s={s} />}
        </>
      )}
    </>
  );
}

function Decision({ s }: { s: P1Summary }) {
  return (
    <>
      <Answer>
        The decision is the <b>authorisation level</b>: how many seats each cabin of each flight may sell above physical capacity.
        Revenue Management re-sets it daily up to departure. Too low and seats fly empty; too high and we deny boarding, pay
        EU/UK261 compensation and damage loyalty. The model doesn't make the decision, it feeds a cost optimiser that does.
      </Answer>
      <div className="grid g2">
        <div className="card">
          <h3>Who and when</h3>
          <p><b>Who decides:</b> RM analysts, per flight-cabin, via the RM system's overbooking module.</p>
          <p><b>Granularity:</b> flight × cabin × day before departure (the passenger list changes daily).</p>
          <p><b>Trade-off:</b> empty seat = marginal fare we could have sold (<i>spoilage</i>); denied boarding = compensation +
            rebooking + hotel + goodwill + churn risk.</p>
        </div>
        <div className="card">
          <h3>Why it matters</h3>
          <p>Fewer empty seats on flights with a lot of flexible business fares; fewer denied boardings on flights full of
            non-refundable leisure fares that a route average treats the same.</p>
          <p><b>Out of scope (say it out loud):</b> fare pricing, upgrades to clear an oversold cabin, group bookings.</p>
        </div>
      </div>
      <h2>Economics used (illustrative, £)</h2>
      <Table rows={s.economics} cols={[
        { key: "haul", label: "Haul" }, { key: "cabin", label: "Cabin" },
        { key: "spoil", label: "Empty seat £", num: true, fmt: (v) => gbp(v as number) },
        { key: "db", label: "Denied boarding £", num: true, fmt: (v) => gbp(v as number) },
      ]} />
    </>
  );
}

function MetricTab({ s }: { s: P1Summary }) {
  const saving = s.costs.baseline - s.costs.model;
  const dDb = s.denied_per_10k.model - s.denied_per_10k.baseline;
  const dEmpty = s.empty.model - s.empty.baseline;
  return (
    <>
      <Answer>
        The success metric is <b>total spoilage + denied-boarding cost per flight</b>, with a guardrail on <b>denied boardings per
        10,000 passengers</b>. Model accuracy is a diagnostic, not the goal. The baseline is what RM does today: the historical
        no-show rate for that route and cabin, applied to every passenger.
      </Answer>
      <div className="grid g4 metrics">
        <Metric label="Cost: no overbooking" value={gbp(s.costs.none)} />
        <Metric label="Cost: route-average baseline" value={gbp(s.costs.baseline)} />
        <Metric label="Cost: ML model" value={gbp(s.costs.model)} delta={`−${gbp(saving)} vs baseline`} tone="good" />
        <Metric label="Saving per 1,000 flights" value={gbp(s.costs.saving_per_1k_flights)} />
        <Metric label="Denied boardings / 10k pax: baseline" value={num(s.denied_per_10k.baseline, 1)} />
        <Metric label="Denied boardings / 10k pax: model" value={num(s.denied_per_10k.model, 1)} delta={num(dDb, 1)} tone={dDb < 0 ? "good" : "bad"} />
        <Metric label="Empty seats: baseline" value={num(s.empty.baseline)} />
        <Metric label="Empty seats: model" value={num(s.empty.model)} delta={num(dEmpty)} tone={dEmpty < 0 ? "good" : "bad"} />
      </div>
      <p className="caption">
        Test period May–Aug 2026: {num(s.flights)} flights, {num(s.compartments)} flight-cabins, {num(s.bookings)} bookings.
        Scored on what actually happened, not on the model's own expectations.
      </p>
      <h2>How to state it in the interview</h2>
      <ul>
        <li><b>North-star:</b> £ cost of spoilage + denied boarding per departure, measured in an A/B by <b>flight number</b>
          (randomise flights, not passengers: the decision is made per flight).</li>
        <li><b>Guardrails:</b> involuntary denied boardings per 10k pax, volunteers needed at the gate, NPS on affected flights.</li>
        <li><b>Diagnostic:</b> calibration of predicted no-shows per flight; this matters more than AUC because the optimiser sums probabilities.</li>
      </ul>
    </>
  );
}

function DataTab({ s }: { s: P1Summary }) {
  return (
    <>
      <Answer>
        One row per booked passenger per flight-cabin, with what was known at the decision point (T-3 days) and the label: did
        they board? Sources: reservations (PNR), loyalty, schedule and departure control. Split by <b>time</b>, never at random.
      </Answer>
      <Table rows={[
        { source: "Reservations (PNR)", fields: "fare family, channel, booking lead time, party size, Saturday-night stay", watch: "fare rules decide whether a no-show forfeits the ticket" },
        { source: "Loyalty", fields: "tier, prior trips, prior no-shows", watch: "only for identified members; shrink small histories" },
        { source: "Schedule / connections", fields: "departure hour, inbound connection & minutes", watch: "misconnects look like no-shows; separate them where possible" },
        { source: "Departure control", fields: "boarded / no-show / go-show", watch: "the label; must exclude denied-boarded passengers" },
      ]} cols={[{ key: "source", label: "Source" }, { key: "fields", label: "Fields" }, { key: "watch", label: "Watch-outs" }]} />
      <p style={{ marginTop: 14 }}>
        <b>Split:</b> train Jan 2025–Apr 2026 ({num(s.n.train)} rows), test May–Aug 2026 ({num(s.n.test)}), "live" Sep–Oct 2026
        ({num(s.n.live)}) for monitoring. <b>Leakage to avoid:</b> online check-in status (only exists at T-24h), and anything recorded after the decision point.
      </p>
      <h2>Sample rows (synthetic)</h2>
      <Table rows={s.sample} />
    </>
  );
}

function ModelTab({ s }: { s: P1Summary }) {
  const rows = (["baseline", "model"] as const).map((k) => ({ model: k, ...s.metrics[k] }));
  const imp = [...s.importance].reverse();
  return (
    <>
      <Answer>
        Gradient-boosted trees on passenger-level features give a calibrated P(no-show) per passenger. Adding those
        probabilities gives the full distribution of how many people show up (a Poisson-binomial), and the optimiser picks the
        overbooking level with the lowest expected cost. A logistic regression is a fine v1; keep the GBM only if it pays for itself.
      </Answer>
      <Table rows={rows} cols={[
        { key: "model", label: "" }, { key: "auc", label: "AUC", num: true }, { key: "log_loss", label: "Log-loss", num: true },
        { key: "brier", label: "Brier", num: true }, { key: "ece", label: "Calibration error", num: true },
        { key: "compartment_mae_noshows", label: "MAE no-shows per cabin", num: true },
      ]} />
      <div className="grid g2" style={{ marginTop: 14 }}>
        <ChartCard title="Calibration: predicted vs observed no-show rate">
          <ResponsiveContainer>
            <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis type="number" dataKey="predicted" domain={[0, 0.5]} tickFormatter={(v) => pct(v, 0)} name="predicted" />
              <YAxis type="number" dataKey="observed" domain={[0, 0.5]} tickFormatter={(v) => pct(v, 0)} name="observed" />
              <Tooltip formatter={(v: number) => pct(v)} />
              <Legend />
              <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 0.5, y: 0.5 }]} stroke="#999" strokeDasharray="4 4" />
              <Scatter isAnimationActive={false} name="baseline" data={s.calibration.baseline} fill={C.baseline} line />
              <Scatter isAnimationActive={false} name="model" data={s.calibration.model} fill={C.model} line />
            </ScatterChart>
          </ResponsiveContainer>
        </ChartCard>
        <ChartCard title="Permutation importance (log-loss increase)">
          <ResponsiveContainer>
            <BarChart data={imp} layout="vertical" margin={{ top: 8, right: 16, bottom: 8, left: 40 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis type="number" />
              <YAxis type="category" dataKey="feature" width={110} />
              <Tooltip formatter={(v: number) => v.toFixed(4)} />
              <Bar isAnimationActive={false} dataKey="importance" fill={C.model} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>
      <h2>Points worth making</h2>
      <ul>
        <li>The model ranks passengers much better (AUC {s.metrics.model.auc.toFixed(2)} vs {s.metrics.baseline.auc.toFixed(2)}), but the £ gain
          is smaller, because no-shows <b>average out over a cabin</b>. That's why the business metric has to be cost, not AUC.</li>
        <li><b>Calibration matters more than ranking</b> because the optimiser adds probabilities together.</li>
        <li><b>Decision layer:</b> for each level capacity + k, expected cost = E[denied] × DB cost + E[empty] × seat value. Pick the cheapest k, capped at 25% of capacity.</li>
      </ul>
    </>
  );
}

function Tool() {
  const { data: flights, error } = useFetch(() => get<P1FlightOption[]>("/api/p1/flights"), []);
  const [sel, setSel] = useState<string>("");
  const [db, setDb] = useState<number>(0);
  const [spoil, setSpoil] = useState<number>(0);
  const [reveal, setReveal] = useState(false);

  useEffect(() => {
    if (flights?.length && !sel) pick(`${flights[0].flight_id}|${flights[0].cabin}`, flights);
  }, [flights]); // eslint-disable-line react-hooks/exhaustive-deps

  function pick(v: string, list = flights ?? []) {
    const f = list.find((x) => `${x.flight_id}|${x.cabin}` === v);
    if (!f) return;
    setSel(v); setDb(f.db_cost); setSpoil(f.spoil_cost); setReveal(false);
  }

  // debounce selection and costs together so a flight change never fires with stale costs
  const query = useDebounced(sel ? `${sel}|${db}|${spoil}` : "", 250);
  const { data: f } = useFetch(() => {
    if (!query) return Promise.reject(new Error("no flight"));
    const [fid, cabin, qDb, qSpoil] = query.split("|");
    return get<P1Flight>(`/api/p1/flight?flight_id=${fid}&cabin=${cabin}&db=${qDb}&spoil=${qSpoil}`);
  }, [query]);

  if (!flights) return <Loading error={error} />;
  return (
    <>
      <Answer>
        The users are RM analysts. They don't want probabilities, they want a recommended authorisation level, the risk behind it,
        and the reason. They can override it with a logged reason, and the overrides become training signal.
      </Answer>
      <div className="grid" style={{ gridTemplateColumns: "3fr 1fr 1fr" }}>
        <Select label="Flight-cabin (sorted by baseline vs model disagreement)" value={sel}
          options={flights.map((x) => ({ value: `${x.flight_id}|${x.cabin}`, label: x.label }))} onChange={(v) => pick(v)} />
        <label className="field"><span>Denied-boarding cost £</span>
          <input type="number" step={50} value={db} onChange={(e) => setDb(Number(e.target.value))} /></label>
        <label className="field"><span>Empty-seat value £</span>
          <input type="number" step={10} value={spoil} onChange={(e) => setSpoil(Number(e.target.value))} /></label>
      </div>
      {!f ? <Loading /> : <FlightView f={f} reveal={reveal} setReveal={setReveal} />}
    </>
  );
}

function FlightView({ f, reveal, setReveal }: { f: P1Flight; reveal: boolean; setReveal: (v: boolean) => void }) {
  const cap = f.capacity;
  const recommended = cap + f.k_model;
  const outcome = (shows: number) => `${shows} showed → ${Math.max(shows - cap, 0)} denied, ${Math.max(cap - shows, 0)} empty`;
  return (
    <>
      <div className="grid g4 metrics">
        <Metric label="Recommended authorisation (model)" value={recommended} delta={`+${f.k_model} over ${cap} seats`} />
        <Metric label="Today's rule (route average)" value={cap + f.k_baseline} delta={`+${f.k_baseline}`} />
        <Metric label="Expected no-shows at that level" value={num(f.expected_noshows, 1)} />
        <Metric label="P(at least one denied boarding)" value={pct(f.p_any_denied, 0)}
          delta={`E[denied] ${num(f.expected_denied, 2)} · E[empty] ${num(f.expected_empty, 1)}`} />
      </div>
      <div className="grid g2" style={{ marginTop: 14 }}>
        <ChartCard title="Expected cost by authorisation level">
          <ResponsiveContainer>
            <LineChart data={f.curve} margin={{ top: 8, right: 16, bottom: 8, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="accepted" type="number" domain={["dataMin", "dataMax"]} />
              <YAxis tickFormatter={(v) => gbp(v)} width={70} />
              <Tooltip formatter={(v: number) => gbp(v)} labelFormatter={(l) => `${l} bookings accepted`} />
              <Legend />
              <ReferenceLine x={recommended} stroke={C.model} strokeDasharray="4 4" label={{ value: "recommended", position: "top" }} />
              <Line isAnimationActive={false} dataKey="exp_cost_baseline" name="route-average view" stroke={C.baseline} dot={false} strokeWidth={2} />
              <Line isAnimationActive={false} dataKey="exp_cost" name="model view" stroke={C.model} dot={false} strokeWidth={3} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
        <ChartCard title={`How many will show up if we accept ${recommended}?`} caption="Red bars: more passengers than seats.">
          <ResponsiveContainer>
            <BarChart data={f.distribution} margin={{ top: 8, right: 16, bottom: 8, left: 0 }} barCategoryGap={0}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="shows" />
              <YAxis tickFormatter={(v) => pct(v, 0)} />
              <Tooltip formatter={(v: number) => pct(v)} labelFormatter={(l) => `${l} passengers show`} />
              <ReferenceLine x={cap} stroke="#888" label={{ value: "capacity", position: "top" }} />
              <Bar isAnimationActive={false} dataKey="p" name="probability">
                {f.distribution.map((d) => <Cell key={d.shows} fill={d.shows > cap ? C.bad : C.model} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>
      <h2>Why this flight differs from the route average: highest-risk bookings</h2>
      <Table rows={f.risky} cols={[
        { key: "booking_seq", label: "#", num: true }, { key: "fare_family", label: "Fare" }, { key: "channel", label: "Channel" },
        { key: "tier", label: "Tier" }, { key: "lead_days", label: "Lead days", num: true }, { key: "connecting", label: "Connecting", num: true },
        { key: "connection_mins", label: "Conn. mins", num: true }, { key: "party_size", label: "Party", num: true },
        { key: "prior_trips", label: "Prior trips", num: true }, { key: "prior_noshows", label: "Prior no-shows", num: true },
        { key: "p_model", label: "P(no-show)", num: true, fmt: (v) => pct(v as number, 0) },
      ]} />
      <p className="caption">
        Flex fares on this flight: {pct(f.flex_share, 0)} · mean model P(no-show) {pct(f.mean_p_model)} vs route average {pct(f.mean_p_baseline)}
      </p>
      <div className="card" style={{ marginTop: 14 }}>
        <h3>Analyst override (logged for feedback and audit)</h3>
        <div className="grid" style={{ gridTemplateColumns: "1fr 3fr" }}>
          <label className="field"><span>Override authorisation</span><input type="number" defaultValue={recommended} key={recommended} /></label>
          <label className="field"><span>Reason</span>
            <select defaultValue=""><option value="">— none —</option><option>Known group / event</option><option>Aircraft swap expected</option>
              <option>Strike / disruption risk</option><option>Other</option></select></label>
        </div>
      </div>
      <div style={{ marginTop: 14 }}>
        <Toggle label="Reveal what actually happened" checked={reveal} onChange={setReveal} />
        {reveal && (
          <div className="callout good">
            Model level ({recommended}): {outcome(f.actual.model.shows)}. Baseline level ({cap + f.k_baseline}): {outcome(f.actual.baseline.shows)}.
          </div>
        )}
      </div>
    </>
  );
}

function Monitor({ s }: { s: P1Summary }) {
  return (
    <>
      <Answer>
        Monitor three layers: <b>inputs</b> (drift in channel and fare mix), <b>predictions</b> (predicted vs actual no-shows per
        flight, weekly) and <b>outcomes</b> (denied boardings and spoilage against a holdout of flights still on the old rule).
        Retire or retrain on pre-agreed triggers, not gut feel.
      </Answer>
      <div className="grid" style={{ gridTemplateColumns: "3fr 2fr" }}>
        <ChartCard title="Monthly calibration check">
          <ResponsiveContainer>
            <LineChart data={s.monthly} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="ym" />
              <YAxis tickFormatter={(v) => pct(v, 0)} domain={["auto", "auto"]} />
              <Tooltip formatter={(v: number) => pct(v)} />
              <Legend />
              <ReferenceArea x1="2026-09" x2="2026-10" fill={C.bad} fillOpacity={0.12} label={{ value: "live: new OTA partner", position: "insideTop" }} />
              <Line isAnimationActive={false} dataKey="actual" name="actual no-show rate" stroke={C.actual} strokeWidth={3} />
              <Line isAnimationActive={false} dataKey="predicted" name="model predicted" stroke={C.model} strokeWidth={2} />
              <Line isAnimationActive={false} dataKey="baseline" name="route-average baseline" stroke={C.baseline} strokeDasharray="4 4" />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
        <div>
          <h3>Input drift (PSI, train vs live)</h3>
          <Table rows={s.drift} />
        </div>
      </div>
      <h2>Retirement / retrain criteria, with live status</h2>
      <Criteria rows={s.criteria} />
      <div className="callout warn">
        <b>Diagnosis:</b> from Sep 2026 the OTA share doubled and those bookings no-show far more often. The model under-predicts by
        ~2pp, so it now <b>under-overbooks</b>. Action: retrain with recent weeks, add an OTA-partner feature, and tighten the
        overbooking cap until the retrained model passes calibration.
      </div>
    </>
  );
}
