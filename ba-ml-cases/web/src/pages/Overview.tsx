import { STEPS, Table } from "../components";

const BLURBS = [
  "Which decision changes, who makes it, how often, at what granularity. The model serves the decision.",
  "One business metric in £ or service terms, guardrails, and what's done today. Beat the baseline or don't ship.",
  "Sources, the grain of a row, what's known at decision time, the label, and a time-based split.",
  "Simplest model that could work first, then the decision layer that turns predictions into actions.",
  "Who uses it, what they see, how they override it, and how the overrides feed back.",
  "Inputs, predictions, outcomes. Pre-agreed thresholds to retrain, fall back, or retire.",
];

const SUMMARY = [
  { case: "No-shows", decision: "Authorisation level per flight-cabin", metric: "£ spoilage + denied-boarding cost (vs route-average no-show rate)", data: "PNR, loyalty, schedule, DCS label", model: "GBM P(no-show) → Poisson-binomial → cost-minimising k", ui: "RM analyst: recommended level, risk, override with reason", monitor: "Calibration per flight, PSI on channel/fare mix, A/B vs holdout flights" },
  { case: "Offers", decision: "Which one card to show in the app", metric: "Margin/session net of displacement (vs current waterfall rule)", data: "Impressions + propensity, PNR, loyalty, inventory", model: "GBM P(accept | offer) × margin, guardrails; bandit v2", ui: "Customer card + commercial console", monitor: "Take-rate calibration, IPS on exploration slice, 5% holdout" },
  { case: "Call centre", decision: "Agents per hour for next 6–48h", metric: "% disrupted hours meeting SL per £ (vs same hour last week)", data: "ACD calls + OCC cancellations at announcement time", model: "GBM Poisson + quantiles → Erlang C", ui: "WFM duty manager: event view + what-if", monitor: "Bias on disrupted hours, coverage, structural breaks" },
];

export default function Overview() {
  return (
    <>
      <h1>How would you build X for an airline?</h1>
      <p className="subtitle">Use one structure every time. Each case in the sidebar is built end to end along it, with real models behind every tab.</p>
      <div className="grid g6">
        {STEPS.map((s, i) => (
          <div className="card" key={s}>
            <h3>{i + 1}</h3>
            <strong>{s}</strong>
            <p style={{ color: "var(--muted)", fontSize: 13.5, marginTop: 6 }}>{BLURBS[i]}</p>
          </div>
        ))}
      </div>
      <h2>Two-minute answers</h2>
      <Table
        rows={SUMMARY}
        cols={[
          { key: "case", label: "" }, { key: "decision", label: "Decision" }, { key: "metric", label: "Metric (baseline)" },
          { key: "data", label: "Data" }, { key: "model", label: "Model" }, { key: "ui", label: "UI" }, { key: "monitor", label: "Monitor / retire" },
        ]}
      />
      <h2>Things that impress in these interviews</h2>
      <ul>
        <li><b>Say the decision before the model.</b> "The model doesn't set the level; the optimiser does, using the model's probabilities."</li>
        <li><b>Separate the model metric from the business metric</b>, and explain why they can disagree (no-shows average out across a cabin; acceptance isn't incrementality).</li>
        <li><b>Use a time-based split and only features available at decision time</b> (check-in status, cancellation <i>announcement</i> time).</li>
        <li><b>Name the feedback loop</b>: an offer model that only logs its own choices stops learning, so keep an exploration slice.</li>
        <li><b>Pre-agree retirement</b>: "If it doesn't beat the holdout for 8 weeks, we switch it off."</li>
      </ul>
    </>
  );
}
