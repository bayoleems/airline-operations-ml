import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { get, post, type Customer, type OfferScores, type OffersSummary } from "../api";
import {
  Answer, AtAGlance, C, CaseTabs, ChartCard, Criteria, Details, Loading, Metric, Select, Slider, Table, Term, Toggle, gbp, gbp2, num, pct,
  useDebounced, useFetch, useTabRoute, worst,
} from "../components";

export default function Offers() {
  const [tab, setTab] = useTabRoute("offers");
  const { data: s, error } = useFetch(() => get<OffersSummary>("/api/offers/summary"), []);
  return (
    <>
      <h1>Offer Recommender</h1>
      <p className="subtitle">Chooses the one upgrade or extra to show each customer in the app, weighing likelihood to buy against profit.</p>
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

function Glance({ s, openTool }: { s: OffersSummary; openTool: () => void }) {
  const status = worst(s.criteria);
  return (
    <AtAGlance
      decision={<>Which single offer card to show each customer in the app: seat, bag, lounge, Fast Track, an upgrade, or nothing.</>}
      result={{
        headline: <>+{pct(s.lift, 0)} margin per session</>,
        detail: <>{gbp2(s.ml.true_margin_per_session)} vs {gbp2(s.rule.true_margin_per_session)} with today's rule, at the same
          <Term k="takerate"> take rate</Term> ({pct(s.ml.true_accept_rate, 0)}). Estimated offline; needs an A/B test to confirm.</>,
      }}
      health={{
        status,
        headline: status === "ok" ? "Healthy" : "Needs attention",
        detail: <>Predicted and actual take rates match week to week and inputs are stable. Next proof point: the
          <Term k="holdout"> 5% holdout</Term> on the old rule.</>,
      }}
      onOpenTool={openTool}
    />
  );
}

function Decision({ s }: { s: OffersSummary }) {
  return (
    <>
      <Answer>
        The decision is <b>which single offer card to show</b> a customer when they open Manage My Booking: extra-legroom seat, bag,
        lounge, Fast Track, a paid upgrade, or nothing. One slot means every choice has an opportunity cost. Upgrades also carry a
        <b> <Term k="displacement">displacement cost</Term></b>: a premium seat given away cheaply may be one we could have sold at full fare.
      </Answer>
      <div className="grid g2">
        <div className="card">
          <h3>Today vs what changes</h3>
          <p><b>Today:</b> a fixed list of rules: no seat chosen, offer a seat; saver fare, offer a bag; and so on.</p>
          <p><b>We change it to:</b> a per-customer choice of the offer with the highest <b>expected margin</b>, the chance of buying times the margin,
            subject to eligibility and guardrails.</p>
        </div>
        <div className="card">
          <h3>Constraints to state up front</h3>
          <ul>
            <li>Eligibility: no lounge offer to Silver/Gold or Club passengers; no bag offer when bags are included.</li>
            <li>Upgrades only when premium-cabin load factor keeps displacement cost low.</li>
            <li>Frequency caps and no dark patterns: the customer must still be able to manage their booking.</li>
          </ul>
        </div>
      </div>
      <h2>Offer catalogue</h2>
      <Table rows={s.catalog} cols={[
        { key: "offer", label: "Offer" },
        { key: "short", label: "Short-haul £", num: true, fmt: (v) => gbp(v as number) },
        { key: "long", label: "Long-haul £", num: true, fmt: (v) => gbp(v as number) },
      ]} />
    </>
  );
}

function MetricTab({ s }: { s: OffersSummary }) {
  const dTake = (s.ml.true_accept_rate - s.rule.true_accept_rate) * 100;
  return (
    <>
      <Answer>
        The north-star is <b><Term k="incrementality">incremental</Term> <Term k="ancillary">ancillary</Term> margin per app session</b>, net of upgrade displacement. Guardrails: take rate
        (customers aren't shown things they don't want), complaints and app rating, and premium-cabin yield. The baseline is the
        current rule, measured on a holdout.
      </Answer>
      <div className="grid g4 metrics">
        <Metric label="Margin / session: current rule" value={gbp2(s.rule.true_margin_per_session)} />
        <Metric label="Margin / session: ML policy" value={gbp2(s.ml.true_margin_per_session)} delta={`${s.lift >= 0 ? "+" : ""}${pct(s.lift, 0)}`} tone="good" />
        <Metric label="Take rate: rule" value={pct(s.rule.true_accept_rate)} />
        <Metric label="Take rate: ML" value={pct(s.ml.true_accept_rate)} delta={`${dTake >= 0 ? "+" : ""}${dTake.toFixed(1)}pp`} />
      </div>
      <h2>How each policy would have done (<Term k="ips">offline evaluation</Term>)</h2>
      <Table rows={s.evals} cols={[
        { key: "policy", label: "Policy" },
        { key: "true_margin_per_session", label: "£ per session (true)", num: true, fmt: (v) => gbp2(v as number) },
        { key: "ips", label: "£ per session (estimated from logs)", num: true, fmt: (v) => gbp2(v as number) },
        { key: "true_accept_rate", label: "True take rate", num: true, fmt: (v) => pct(v as number) },
      ]} />
      <p style={{ marginTop: 14 }}>
        <b>Why IPS:</b> we only see the outcome of the offer that was <i>shown</i>. Because 20% of sessions show a random eligible offer
        and every impression logs its probability, we can re-weight the logs to estimate how a new policy <i>would</i> have done,
        before any live test. Here the estimate lands close to the true value, which only a simulator can tell us.
      </p>
      <p><b>Trap to name:</b> <i>acceptance ≠ incrementality.</i> Someone who buys a bag in the app might have bought it at the airport
        anyway. The final readout should be an A/B test against a holdout, measuring total ancillary spend per customer.</p>
    </>
  );
}

function DataTab({ s }: { s: OffersSummary }) {
  return (
    <>
      <Answer>
        One row per offer impression: customer and trip context at the moment of the session, the offer and price shown, the
        <b> <Term k="propensity">logging propensity</Term></b>, and whether it was bought. Sources: PNR, loyalty, app analytics, the ancillary order system, and
        inventory (premium-cabin load factor) for displacement.
      </Answer>
      <Table rows={[
        { source: "PNR", fields: "haul, cabin, fare family (bags included?), party size, Saturday-night stay, lead time, days to departure, seat chosen" },
        { source: "Loyalty", fields: "tier, past 12-month ancillary spend" },
        { source: "App analytics", fields: "device, session timestamp, impression, click, purchase" },
        { source: "Inventory / RM", fields: "premium-cabin load factor and fare (for displacement cost)" },
        { source: "Offer log", fields: "offer shown, price, propensity (needed for unbiased evaluation)" },
      ]} cols={[{ key: "source", label: "Source" }, { key: "fields", label: "Fields" }]} />
      <p style={{ marginTop: 14 }}>
        <b>Split:</b> first 9 months train ({num(s.n.train)} sessions), last 3 months test ({num(s.n.test)}).
        <b> Feedback-loop warning:</b> if we only log what the model chooses, we stop learning about offers it never shows. Keep an
        <Term k="exploration">exploration slice</Term> (here 20%; in production 5–10%).
      </p>
      <Details summary="Show sample rows (synthetic)"><Table rows={s.sample} /></Details>
    </>
  );
}

function ModelTab({ s }: { s: OffersSummary }) {
  const policies = Object.keys(s.mix[0] ?? {}).filter((k) => k !== "offer");
  return (
    <>
      <Answer>
        One gradient-boosted classifier for P(accept | customer, offer, price), with the offer as a feature so it shares strength
        across products. The policy layer multiplies by margin net of displacement and applies the guardrails. A contextual bandit
        that keeps exploring on its own is the natural v2.
      </Answer>
      <div className="grid g2">
        <Metric label="AUC (all offers)" value={s.overall.auc.toFixed(3)} />
        <Metric label="Calibration error" value={s.overall.ece.toFixed(4)} />
      </div>
      <h2>Per offer</h2>
      <Table rows={s.per_offer} cols={[
        { key: "label", label: "Offer" }, { key: "impressions", label: "Impressions", num: true },
        { key: "accept_rate", label: "Actual take rate", num: true, fmt: (v) => pct(v as number, 2) },
        { key: "predicted", label: "Predicted", num: true, fmt: (v) => pct(v as number, 2) },
        { key: "auc", label: "AUC", num: true, fmt: (v) => (v as number).toFixed(3) },
        { key: "avg_margin_if_sold", label: "Avg margin £", num: true, fmt: (v) => gbp(v as number) },
      ]} />
      <div style={{ marginTop: 14 }}>
        <ChartCard title="Which offers each policy shows" height={320}>
          <ResponsiveContainer>
            <BarChart data={s.mix} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="offer" interval={0} tick={{ fontSize: 11 }} />
              <YAxis tickFormatter={(v) => pct(v, 0)} />
              <Tooltip formatter={(v: number) => pct(v)} />
              <Legend />
              {policies.map((p, i) => <Bar isAnimationActive={false} key={p} dataKey={p} fill={C.extra[i % C.extra.length]} />)}
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>
      <h2>What the model learned that the rule can't express</h2>
      <ul>
        <li>Families of three or more on saver fares get a bag offer. Couples on leisure trips with high past spend get a Premium Economy upgrade.</li>
        <li>Club upgrades for high-spend Gold/Silver members, but <b>only when the premium cabin isn't filling up</b>: displacement turns the margin negative above about 85% load factor.</li>
        <li>Fast Track barely appears: low price, low margin. The rule showed it to 20% of sessions.</li>
      </ul>
    </>
  );
}

const CABIN_LABEL: Record<string, string> = { M: "Economy", W: "Premium Economy", J: "Business" };

function Tool() {
  const [c, setC] = useState<Customer>({
    tier: "blue", haul: "long", cabin: "M", fare_family: "saver", party_size: 2, sat_night_stay: 1, lead_days: 60,
    days_to_departure: 5, has_seat: 0, past_ancillary_spend: 120, device: "ios", premium_load_factor: 0.75,
  });
  const set = <K extends keyof Customer>(k: K, v: Customer[K]) => setC((old) => {
    const next = { ...old, [k]: v };
    if (next.haul === "short" && next.cabin === "W") next.cabin = "M";
    if (next.cabin !== "M" && next.fare_family === "saver") next.fare_family = "standard";
    return next;
  });
  const dc = useDebounced(c, 150);
  const { data: r, error } = useFetch(() => post<OfferScores>("/api/offers/score", dc), [JSON.stringify(dc)]);
  const cabins = c.haul === "long" ? ["M", "W", "J"] : ["M", "J"];
  const fares = c.cabin === "M" ? ["saver", "standard", "flex"] : ["standard", "flex"];

  return (
    <>
      <Answer>
        Two users. The <b>customer</b> sees one clean card with a plain reason. The <b>commercial / digital team</b> sees the scores
        behind it and the guardrails (including <Term k="loadfactor">load factor</Term>), and can pause an offer type.
      </Answer>
      <div className="grid" style={{ gridTemplateColumns: "minmax(240px, 2fr) 3fr", alignItems: "start" }}>
        <div className="card">
          <h3>Build a customer</h3>
          <div className="seg">
            {(["long", "short"] as const).map((h) => (
              <button key={h} className={c.haul === h ? "active" : ""} onClick={() => set("haul", h)}>{h === "long" ? "Long-haul" : "Short-haul"}</button>
            ))}
          </div>
          <Select label="Cabin booked" value={c.cabin} options={cabins.map((x) => ({ value: x, label: CABIN_LABEL[x] }))} onChange={(v) => set("cabin", v)} />
          <Select label="Fare family" value={c.fare_family} options={fares.map((x) => ({ value: x, label: x }))} onChange={(v) => set("fare_family", v)} />
          <Select label="Loyalty tier" value={c.tier} options={["none", "blue", "bronze", "silver", "gold"].map((x) => ({ value: x, label: x }))} onChange={(v) => set("tier", v)} />
          <Slider label="Party size" value={c.party_size} min={1} max={4} onChange={(v) => set("party_size", v)} />
          <Toggle label="Saturday-night stay (leisure signal)" checked={c.sat_night_stay === 1} onChange={(v) => set("sat_night_stay", v ? 1 : 0)} />
          <Toggle label="Already chose a seat" checked={c.has_seat === 1} onChange={(v) => set("has_seat", v ? 1 : 0)} />
          <Slider label="Days to departure" value={c.days_to_departure} min={0} max={29} onChange={(v) => set("days_to_departure", v)} />
          <Slider label="Ancillary spend, last 12 months" value={c.past_ancillary_spend} min={0} max={800} step={10} onChange={(v) => set("past_ancillary_spend", v)} fmt={gbp} />
          <Slider label="Premium-cabin load factor (from RM)" value={c.premium_load_factor} min={0.3} max={1} step={0.01} onChange={(v) => set("premium_load_factor", v)} fmt={(v) => pct(v, 0)} />
        </div>
        <div>
          {!r ? <Loading error={error} /> : (
            <>
              {r.top ? (
                <div className="offer-card">
                  <div className="eyebrow">YOUR {c.haul === "long" ? "LONG-HAUL" : "EUROPE"} TRIP</div>
                  <div className="title">{r.top.offer}</div>
                  <div className="reason">{r.top.reason}</div>
                  <div className="row"><span className="price">{gbp(r.top.price)}</span><span className="add">Add</span></div>
                </div>
              ) : <div className="callout warn">No eligible offer: show no card.</div>}
              <p className="caption">Mock app card: what the customer sees.</p>
              <h2>What the commercial team sees</h2>
              <Table rows={r.offers} cols={[
                { key: "offer", label: "Offer" },
                { key: "p_accept", label: "P(accept)", num: true, fmt: (v) => pct(v as number) },
                { key: "margin", label: "Margin £", num: true, fmt: (v) => gbp(v as number) },
                { key: "expected", label: "Expected £", num: true, fmt: (v) => gbp2(v as number) },
                { key: "status", label: "Status" },
              ]} />
              <p className="caption">Try: long-haul Economy, Gold, high spend, then drag the load factor past 90% and watch the Business upgrade get blocked.</p>
            </>
          )}
        </div>
      </div>
    </>
  );
}

function Monitor({ s }: { s: OffersSummary }) {
  return (
    <>
      <Answer>
        Monitor take rate against prediction per offer weekly, input drift, and, above all, <b>margin per session against a permanent
        5% holdout</b> on the old rule. Retire if the holdout catches up; retrain whenever the catalogue or prices change.
      </Answer>
      <div className="grid" style={{ gridTemplateColumns: "3fr 2fr" }}>
        <ChartCard title="Weekly take rate: predicted vs actual (test period)">
          <ResponsiveContainer>
            <LineChart data={s.weekly} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="week" tickFormatter={(v: string) => v.slice(5, 10)} />
              <YAxis tickFormatter={(v) => pct(v, 1)} domain={["auto", "auto"]} />
              <Tooltip formatter={(v: number) => pct(v, 2)} />
              <Legend />
              <Line isAnimationActive={false} dataKey="actual" name="actual take rate" stroke={C.actual} strokeWidth={3} dot={false} />
              <Line isAnimationActive={false} dataKey="predicted" name="predicted" stroke={C.model} strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
        <div>
          <h3>Input drift (PSI, train vs test)</h3>
          <Table rows={s.drift} />
        </div>
      </div>
      <h2>Retirement / retrain criteria</h2>
      <Criteria rows={s.criteria} />
    </>
  );
}
