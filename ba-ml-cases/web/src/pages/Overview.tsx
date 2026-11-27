import type { ReactNode } from "react";
import { get, type P1Summary, type P2Summary, type P3Summary } from "../api";
import { Pill, STEPS, gbp2, pct, useFetch, worst } from "../components";

const BLURBS = [
  "Which decision changes, who makes it, how often. The model serves the decision.",
  "One business number (£ or service level), plus what's done today. Beat it or don't ship.",
  "Where the data comes from, one row = what, and only what's known at decision time.",
  "Simplest model that works, then the step that turns predictions into an action.",
  "Who uses it, what they see, and how they override it.",
  "What to watch, and the agreed point to retrain, fall back or switch off.",
];

export default function Overview() {
  const p1 = useFetch(() => get<P1Summary>("/api/p1/summary"), []).data;
  const p2 = useFetch(() => get<P2Summary>("/api/p2/summary"), []).data;
  const p3 = useFetch(() => get<P3Summary>("/api/p3/summary"), []).data;

  return (
    <>
      <h1>How would you build X for an airline?</h1>
      <p className="subtitle">Answer every case in the same six steps. Each case below is built end to end along them.</p>

      <div className="grid g3 case-cards">
        <CaseCard href="noshow" title="01 · No-shows → overbooking" question="How many bookings should each flight accept?"
          result={p1 && <>{pct(p1.denied_per_10k.model / p1.denied_per_10k.baseline - 1, 0)} bumped passengers, lower total cost</>}
          status={p1 && worst(p1.criteria)} note="Drifting: new travel-agent partner" />
        <CaseCard href="offers" title="02 · Upgrades & offers" question="Which offer should the app show this customer?"
          result={p2 && <>{gbp2(p2.ml.true_margin_per_session)} vs {gbp2(p2.rule.true_margin_per_session)} margin per session</>}
          status={p2 && worst(p2.criteria)} note="Stable; confirm with an A/B test" />
        <CaseCard href="callcentre" title="03 · Call centre in disruption" question="How many agents do we need for the next 48 hours?"
          result={p3 && <>{pct(p3.acc_test.wape_model_disrupted, 0)} vs {pct(p3.acc_test.wape_baseline_disrupted, 0)} forecast error when disrupted</>}
          status={p3 && worst(p3.criteria)} note="Over-forecasting since app self-rebooking" />
      </div>

      <h2>The six steps</h2>
      <div className="grid g3">
        {STEPS.map((s, i) => (
          <div className="card step-card" key={s}>
            <strong><span className="step-num">0{i + 1}</span>{s}</strong>
            <p>{BLURBS[i]}</p>
          </div>
        ))}
      </div>

      <h2>What interviewers listen for</h2>
      <ul>
        <li><b>The decision before the model.</b> "The model gives probabilities; a simple cost calculation turns them into the overbooking limit."</li>
        <li><b>A business number, not just accuracy.</b> A better model doesn't always mean more money; say why (no-shows average out across a cabin).</li>
        <li><b>Only data you'd have at the time.</b> No check-in status three days out; cancellations by when they were announced.</li>
        <li><b>A plan for when it goes wrong.</b> "If it doesn't beat the holdout for 8 weeks, we switch it off."</li>
      </ul>
      <p className="caption">New to a term? Open the Glossary in the sidebar, or hover any underlined word.</p>
    </>
  );
}

function CaseCard({ href, title, question, result, status, note }: {
  href: string; title: string; question: string; result?: ReactNode; status?: ReturnType<typeof worst>; note: string;
}) {
  return (
    <div className="card" role="link" tabIndex={0} onClick={() => (window.location.hash = `/${href}`)}
      onKeyDown={(e) => e.key === "Enter" && (window.location.hash = `/${href}`)}>
      <h3>{title}</h3>
      <div className="case-q">{question}</div>
      <div className="case-result">{result ?? "…"}</div>
      <div className="case-note">{status && <Pill s={status} />} {note}</div>
    </div>
  );
}
