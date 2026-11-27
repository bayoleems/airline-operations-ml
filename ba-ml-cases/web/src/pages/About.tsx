const STACK: { group: string; items: { name: string; why: string }[] }[] = [
  {
    group: "Modelling",
    items: [
      { name: "Python 3.12", why: "data generation, training, decision logic" },
      { name: "pandas · NumPy", why: "feature engineering and simulation" },
      { name: "scikit-learn", why: "gradient-boosted trees (classifier, Poisson and quantile regression)" },
      { name: "joblib", why: "saved models and results" },
    ],
  },
  {
    group: "Backend",
    items: [
      { name: "FastAPI · Pydantic", why: "JSON API over the trained models, validated inputs" },
      { name: "Uvicorn", why: "serves the API and the built front end" },
    ],
  },
  {
    group: "Frontend",
    items: [
      { name: "TypeScript · React 18", why: "this UI" },
      { name: "Vite", why: "dev server and production build" },
      { name: "Recharts", why: "charts" },
      { name: "Streamlit · Plotly", why: "a second, all-Python UI for quick iteration" },
    ],
  },
  {
    group: "Delivery",
    items: [
      { name: "Docker", why: "one-command run for reviewers" },
      { name: "Git", why: "history of how it was built" },
    ],
  },
];

const FLOW = [
  { t: "Synthetic data", d: "Bookings, app sessions, hourly calls, with hidden rules and planted drift" },
  { t: "Training", d: "Time-based split, baseline vs model, saved artifacts" },
  { t: "Decision layer", d: "Cost optimiser · expected-margin policy · Erlang C" },
  { t: "FastAPI", d: "Summaries, what-ifs and live scoring as JSON" },
  { t: "React UI", d: "Headline, tools, monitoring" },
];

export default function About() {
  return (
    <>
      <h1>About this project</h1>
      <p className="subtitle">
        A side project: three machine-learning problems an airline actually faces, each built end to end, from data to a tool
        someone could use on Monday morning.
      </p>

      <div className="grid g3">
        <div className="card"><h3>What</h3>
          <p>Overbooking from no-show predictions, choosing in-app offers, and staffing the call centre during disruption.</p></div>
        <div className="card"><h3>How</h3>
          <p>Each case follows one structure: decision → metric & baseline → data → model → tool → monitoring and retirement.</p></div>
        <div className="card"><h3>Why it's credible</h3>
          <p>Every model is scored in £ or service level against what the business does today, on data it never saw.</p></div>
      </div>

      <h2>How it fits together</h2>
      <div className="flow">
        {FLOW.map((f, i) => (
          <div className="flow-step" key={f.t}>
            <div className="flow-num">{String(i + 1).padStart(2, "0")}</div>
            <div className="flow-title">{f.t}</div>
            <div className="flow-desc">{f.d}</div>
          </div>
        ))}
      </div>

      <h2>Tech stack</h2>
      <div className="grid g2">
        {STACK.map((g) => (
          <div className="card" key={g.group}>
            <h3>{g.group}</h3>
            {g.items.map((it) => (
              <div className="stack-row" key={it.name}>
                <span className="stack-name">{it.name}</span>
                <span className="stack-why">{it.why}</span>
              </div>
            ))}
          </div>
        ))}
      </div>

      <h2>Choices worth knowing about</h2>
      <ul>
        <li><b>Synthetic data with known rules.</b> No real airline data was used. Because I wrote the hidden rules, I can check the models learn them, and plant real-world problems (a new sales channel, an app launch) for monitoring to catch.</li>
        <li><b>Simple, standard models.</b> Gradient-boosted trees throughout. The interesting part is the decision layer on top, not the algorithm.</li>
        <li><b>Business metrics first.</b> Cost of empty seats and bumped passengers, margin per app session, service level per £ of staff.</li>
        <li><b>Honest limits.</b> The offers result is an offline estimate that would need an A/B test; two models are shown drifting on purpose.</li>
      </ul>

      <h2>With real data, next steps would be</h2>
      <ul>
        <li>Swap the generators for reservations, departure-control, app and telephony extracts; keep the same pipelines and UI.</li>
        <li>Shadow-run each model next to today's process for a few weeks, then A/B test on flights, customers or days.</li>
        <li>Schedule retraining and wire the monitoring checks to alerts.</li>
      </ul>

      <p className="caption" style={{ marginTop: 24 }}>
        Independent project, not affiliated with or endorsed by any airline. All data is synthetic and every figure is illustrative.
      </p>
    </>
  );
}
