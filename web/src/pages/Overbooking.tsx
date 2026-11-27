import { useEffect, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from "recharts";
import { get, type FlightRecommendation, type FlightOption, type OverbookingSummary } from "../api";
import {
  Answer, AtAGlance, C, CaseTabs, ChartCard, Criteria, Details, Loading, Metric, Select, Table, Term, Toggle, gbp, num, pct,
  useDebounced, useFetch, useTabRoute, worst,
} from "../components";

export default function Overbooking() {
  const [tab, setTab] = useTabRoute("overbooking");
  const { data: s, error } = useFetch(() => get<OverbookingSummary>("/api/overbooking/summary"), []);

  return (
    <>
      <h1>Overbooking Optimiser</h1>
      <p className="subtitle">Predicts which passengers will not turn up, and sets how many bookings each flight cabin should accept.</p>
      {s && <Glance s={s} openTool={() => setTab(4)} />}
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

function Glance({ s, openTool }: { s: OverbookingSummary; openTool: () => void }) {
  const dbChange = s.denied_per_10k.model / s.denied_per_10k.baseline - 1;
  const saving = s.costs.baseline - s.costs.model;
  const last = s.monthly[s.monthly.length - 1];
  const gap = (last.actual - last.predicted) * 100;
  return (
    <AtAGlance
      decision={<>How many bookings to accept on each flight cabin (the <Term k="authorisation">authorisation level</Term>),
        so that <Term k="spoilage">empty seats</Term> plus <Term k="deniedboarding">bumped passengers</Term> cost the least.</>}
      result={{
        headline: <>{pct(dbChange, 0)} bumped passengers</>,
        detail: <>and {gbp(saving)} lower total cost ({pct(saving / s.costs.baseline, 1)}) than today's route-average rule over 4 months,
          with slightly fewer empty seats.</>,
      }}
      health={{
        status: worst(s.criteria),
        headline: gap > 0 ? `Under-predicting by ${gap.toFixed(1)}pp` : `Over-predicting by ${(-gap).toFixed(1)}pp`,
        detail: <>Since September a new travel-agent partner sends bookings that no-show more often (<Term k="drift">drift</Term>). Retrain before relying on it.</>,
      }}
      onOpenTool={openTool}
    />
  );
}

function Decision({ s }: { s: OverbookingSummary }) {
  return (
    <>
      <Answer>
        The decision is the <b><Term k="authorisation">authorisation level</Term></b>: how many seats each cabin of each flight may
        sell above physical capacity. <Term k="rm">Revenue Management</Term> re-sets it daily up to departure. Too low and seats fly
        empty; too high and we <Term k="deniedboarding">deny boarding</Term>, pay <Term k="uk261">UK/EU261</Term> compensation and damage loyalty. The model doesn't make the decision, it feeds a cost optimiser that does.
      </Answer>
      <div className="grid g2">
        <div className="card">
          <h3>Who and when</h3>
          <p><b>Who decides:</b> RM analysts, per flight-cabin, via the RM system's overbooking module.</p>
          <p><b>Granularity:</b> each cabin of each flight, every day before departure (the passenger list changes daily).</p>
          <p><b>Trade-off:</b> empty seat = marginal fare we could have sold (<i>spoilage</i>); denied boarding = compensation +
            rebooking + hotel + goodwill + churn risk.</p>
        </div>
        <div className="card">
          <h3>Why it matters</h3>
          <p>Fewer empty seats on flights with a lot of flexible business fares; fewer denied boardings on flights full of
            non-refundable leisure fares that a route average treats the same.</p>
          <p><b>Out of scope:</b> fare pricing, upgrades to clear an oversold cabin, group bookings.</p>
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

function MetricTab({ s }: { s: OverbookingSummary }) {
  const saving = s.costs.baseline - s.costs.model;
  const dDb = s.denied_per_10k.model - s.denied_per_10k.baseline;
  const dEmpty = s.empty.model - s.empty.baseline;
  return (
    <>
      <Answer>
        The success metric is <b>total <Term k="spoilage">spoilage</Term> + denied-boarding cost per flight</b>, with a guardrail on
        <b> denied boardings per 10,000 passengers</b>. Model accuracy is a diagnostic, not the goal. The <Term k="baseline">baseline</Term> is what RM does today: the historical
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
      <h2>How success is measured</h2>
      <ul>
        <li><b>North-star:</b> £ cost of spoilage + denied boarding per departure, measured in an A/B by <b>flight number</b>
          (randomise flights, not passengers: the decision is made per flight).</li>
        <li><b>Guardrails:</b> involuntary denied boardings per 10k pax, volunteers needed at the gate, NPS on affected flights.</li>
        <li><b>Diagnostic:</b> calibration of predicted no-shows per flight; this matters more than AUC because the optimiser sums probabilities.</li>
      </ul>
    </>
  );
}

function DataTab({ s }: { s: OverbookingSummary }) {
  return (
    <>
      <Answer>
        One row per booked passenger per flight-cabin, with what was known at the decision point (T-3 days) and the label: did
        they board? Sources: reservations (PNR), loyalty, schedule and departure control. <Term k="timesplit">Split by time</Term>, never at random.
      </Answer>
      <Table rows={[
        { source: "Reservations (PNR)", fields: "fare family, channel, booking lead time, party size, Saturday-night stay", watch: "fare rules decide whether a no-show forfeits the ticket" },
        { source: "Loyalty", fields: "tier, prior trips, prior no-shows", watch: "only for identified members; shrink small histories" },
        { source: "Schedule / connections", fields: "departure hour, inbound connection and minutes", watch: "misconnects look like no-shows; separate them where possible" },
        { source: "Departure control", fields: "boarded / no-show / go-show", watch: "the label; must exclude denied-boarded passengers" },
      ]} cols={[{ key: "source", label: "Source" }, { key: "fields", label: "Fields" }, { key: "watch", label: "Watch-outs" }]} />
      <p style={{ marginTop: 14 }}>
        <b>Split:</b> train Jan 2025–Apr 2026 ({num(s.n.train)} rows), test May–Aug 2026 ({num(s.n.test)}), "live" Sep–Oct 2026
        ({num(s.n.live)}) for monitoring. <b><Term k="leakage">Leakage</Term> to avoid:</b> online check-in status (only exists at T-24h), and anything recorded after the decision point.
      </p>
      <Details summary="Show sample rows (synthetic)"><Table rows={s.sample} /></Details>
    </>
  );
}

function ModelTab({ s }: { s: OverbookingSummary }) {
  const rows = (["baseline", "model"] as const).map((k) => ({ model: k, ...s.metrics[k] }));
  const imp = [...s.importance].reverse();
  return (
    <>
      <Answer>
        <Term k="gbm">Gradient-boosted trees</Term> on passenger-level <Term k="feature">features</Term> give a
        <Term k="calibration"> calibrated</Term> P(no-show) per passenger. Combining those gives the
        <Term k="poissonbinomial"> odds of how many people show up</Term>, and the optimiser picks the
        overbooking level with the lowest expected cost. A logistic regression is a fine v1; keep the GBM only if it pays for itself.
      </Answer>
      <Table rows={rows} cols={[
        { key: "model", label: "" },
        { key: "auc", label: "AUC (ranking)", num: true, fmt: (v) => (v as number).toFixed(2) },
        { key: "ece", label: "Calibration error", num: true, fmt: (v) => (v as number).toFixed(4) },
        { key: "compartment_mae_noshows", label: "No-shows off by, per cabin", num: true, fmt: (v) => num(v as number, 1) },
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
              <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 0.5, y: 0.5 }]} stroke={C.ref} strokeDasharray="4 4" />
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
      <h2>Key points</h2>
      <ul>
        <li>The model ranks passengers much better (AUC {s.metrics.model.auc.toFixed(2)} vs {s.metrics.baseline.auc.toFixed(2)}), but the £ gain
          is smaller, because no-shows <b>average out over a cabin</b>. That's why the business metric has to be cost, not AUC.</li>
        <li><b>Calibration matters more than ranking</b> because the optimiser adds probabilities together.</li>
        <li><b>Decision layer:</b> for each level capacity + k, expected cost = expected bumped passengers times their cost, plus expected empty seats times their value. Pick the cheapest k, capped at 25% of capacity.</li>
      </ul>
    </>
  );
}

function Tool() {
  const { data: flights, error } = useFetch(() => get<FlightOption[]>("/api/overbooking/flights"), []);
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
    return get<FlightRecommendation>(`/api/overbooking/flight?flight_id=${fid}&cabin=${cabin}&db=${qDb}&spoil=${qSpoil}`);
  }, [query]);

  if (!flights) return <Loading error={error} />;
  return (
    <>
      <Answer>
        The users are RM analysts. They don't want probabilities, they want a recommended authorisation level, the risk behind it,
        and the reason. They can override it with a logged reason, and the overrides become training signal.
      </Answer>
      <div className="grid" style={{ gridTemplateColumns: "3fr 1fr 1fr", alignItems: "end" }}>
        <Select label="Flight-cabin (sorted by baseline vs model disagreement)" value={sel}
          options={flights.map((x) => ({ value: `${x.flight_id}|${x.cabin}`, label: x.label }))} onChange={(v) => pick(v)} />
        <label className="field"><span>Bumped passenger £</span>
          <input type="number" step={50} value={db} onChange={(e) => setDb(Number(e.target.value))} /></label>
        <label className="field"><span>Empty-seat value £</span>
          <input type="number" step={10} value={spoil} onChange={(e) => setSpoil(Number(e.target.value))} /></label>
      </div>
      {!f ? <Loading /> : <FlightView f={f} reveal={reveal} setReveal={setReveal} />}
    </>
  );
}

function FlightView({ f, reveal, setReveal }: { f: FlightRecommendation; reveal: boolean; setReveal: (v: boolean) => void }) {
  const cap = f.capacity;
  const recommended = cap + f.k_model;
  const outcome = (shows: number) => `${shows} showed up, so ${Math.max(shows - cap, 0)} bumped and ${Math.max(cap - shows, 0)} empty`;
  const diff = f.k_model - f.k_baseline;
  return (
    <>
      <div className="reco">
        <div className="reco-label">Recommendation</div>
        Accept up to <b>{recommended} bookings</b> for these {cap} seats ({diff >= 0 ? `${diff} more` : `${-diff} fewer`} than today's
        rule of {cap + f.k_baseline}). We expect about <b>{Math.round(f.expected_noshows)} no-shows</b>.{" "}
        {f.p_any_denied < 0.5
          ? <>Most likely nobody is bumped; there's a <b>{pct(f.p_any_denied, 0)} chance</b> at least one passenger is.</>
          : <>There's a <b>{pct(f.p_any_denied, 0)} chance</b> at least one passenger is bumped: the empty seats it avoids are worth that risk.</>}
      </div>
      <div className="grid g4 metrics">
        <Metric label="Recommended limit (model)" value={recommended} delta={`+${f.k_model} over ${cap} seats`} />
        <Metric label="Today's rule (route average)" value={cap + f.k_baseline} delta={`+${f.k_baseline}`} />
        <Metric label="Expected no-shows" value={num(f.expected_noshows, 1)} />
        <Metric label="Chance anyone is bumped" value={pct(f.p_any_denied, 0)}
          delta={`avg ${num(f.expected_denied, 2)} bumped, ${num(f.expected_empty, 1)} empty seats`} />
      </div>
      <div className="grid g2" style={{ marginTop: 14 }}>
        <ChartCard title="Expected cost by authorisation level">
          <ResponsiveContainer>
            <LineChart data={f.curve} margin={{ top: 22, right: 16, bottom: 8, left: 10 }}>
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
            <BarChart data={f.distribution} margin={{ top: 22, right: 16, bottom: 8, left: 0 }} barCategoryGap={0}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="shows" />
              <YAxis tickFormatter={(v) => pct(v, 0)} />
              <Tooltip formatter={(v: number) => pct(v)} labelFormatter={(l) => `${l} passengers show`} />
              <ReferenceLine x={cap} stroke={C.ref} label={{ value: "capacity", position: "top" }} />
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
        Flex fares on this flight: {pct(f.flex_share, 0)}. Mean model P(no-show) {pct(f.mean_p_model)} vs route average {pct(f.mean_p_baseline)}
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

function Monitor({ s }: { s: OverbookingSummary }) {
  return (
    <>
      <Answer>
        Monitor three layers: <b>inputs</b> (<Term k="drift">drift</Term> in channel and fare mix), <b>predictions</b> (predicted vs actual no-shows per
        flight, weekly) and <b>outcomes</b> (denied boardings and spoilage against a <Term k="holdout">holdout</Term> of flights still on the old rule).
        Retire or retrain on <Term k="retire">pre-agreed triggers</Term>, not gut feel.
      </Answer>
      <div className="callout warn">
        <b>What's wrong right now:</b> from September a new travel-agent (OTA) partner doubled the OTA share, and those bookings
        no-show far more often. The model under-predicts no-shows by ~2pp, so it now <b>overbooks too little</b> and seats fly empty.
        <br /><b>Action:</b> retrain on recent weeks with an OTA-partner feature; until then, cap overbooking at today's rule.
      </div>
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
          <h3>Input <Term k="psi">drift (PSI)</Term>, train vs live</h3>
          <Table rows={s.drift} />
        </div>
      </div>
      <h2>Retirement / retrain criteria, with live status</h2>
      <Criteria rows={s.criteria} />
    </>
  );
}
