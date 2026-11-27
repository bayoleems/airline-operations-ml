import type { ReactNode } from "react";
import { get, type CallCentreSummary, type OffersSummary, type OverbookingSummary } from "../api";
import { Pill, STEPS, gbp2, pct, useFetch, worst } from "../components";

const BLURBS = [
  "Which decision changes, who makes it, and how often. The model serves the decision.",
  "One business number in pounds or service level, compared with what is done today.",
  "Where the data comes from, what one row means, and only what is known at decision time.",
  "The simplest model that works, plus the step that turns predictions into an action.",
  "What the user sees: a plain recommendation first, with the detail behind it.",
  "What to watch, and the agreed point to retrain, fall back or switch the model off.",
];

export default function Overview() {
  const overbooking = useFetch(() => get<OverbookingSummary>("/api/overbooking/summary"), []).data;
  const offers = useFetch(() => get<OffersSummary>("/api/offers/summary"), []).data;
  const callCentre = useFetch(() => get<CallCentreSummary>("/api/call-centre/summary"), []).data;

  return (
    <>
      <h1>Airline Operations ML</h1>
      <p className="subtitle">
        Three machine learning projects for everyday airline decisions, each taken from data to a working tool.
      </p>

      <div className="grid g3 case-cards">
        <ProjectCard href="overbooking" num="01" name="Overbooking Optimiser"
          question="How many bookings should each flight accept?"
          result={overbooking && <>{pct(overbooking.denied_per_10k.model / overbooking.denied_per_10k.baseline - 1, 0)} bumped passengers, lower total cost</>}
          status={overbooking && worst(overbooking.criteria)} note="Drifting: new travel agent partner" />
        <ProjectCard href="offers" num="02" name="Offer Recommender"
          question="Which offer should the app show this customer?"
          result={offers && <>{gbp2(offers.ml.true_margin_per_session)} vs {gbp2(offers.rule.true_margin_per_session)} margin per session</>}
          status={offers && worst(offers.criteria)} note="Stable, to be confirmed with an A/B test" />
        <ProjectCard href="call-centre" num="03" name="Call Centre Staffing Forecast"
          question="How many agents do we need for the next 48 hours?"
          result={callCentre && <>{pct(callCentre.acc_test.wape_model_disrupted, 0)} vs {pct(callCentre.acc_test.wape_baseline_disrupted, 0)} forecast error when disrupted</>}
          status={callCentre && worst(callCentre.criteria)} note="Over-forecasting since app self-rebooking" />
      </div>

      <h2>How each project is built</h2>
      <div className="grid g3">
        {STEPS.map((s, i) => (
          <div className="card step-card" key={s}>
            <strong><span className="step-num">0{i + 1}</span>{s}</strong>
            <p>{BLURBS[i]}</p>
          </div>
        ))}
      </div>

      <h2>Principles</h2>
      <ul>
        <li><b>Start from the decision.</b> The model produces probabilities or forecasts; a simple calculation turns them into the overbooking limit, the offer, or the staffing plan.</li>
        <li><b>Measure in money or service, not just accuracy.</b> A better model does not always mean more money. No-shows average out across a cabin, so the overbooking gain is smaller than the accuracy gain.</li>
        <li><b>Use only data available at the time.</b> No check-in status three days before departure; cancellations counted from when they were announced.</li>
        <li><b>Plan for when it stops working.</b> Each project has agreed triggers to retrain, fall back to today's method, or switch the model off.</li>
      </ul>
      <p className="caption">Underlined terms explain themselves on hover. The Glossary page lists them all.</p>
    </>
  );
}

function ProjectCard({ href, num, name, question, result, status, note }: {
  href: string; num: string; name: string; question: string; result?: ReactNode; status?: ReturnType<typeof worst>; note: string;
}) {
  return (
    <div className="card" role="link" tabIndex={0} onClick={() => (window.location.hash = `/${href}`)}
      onKeyDown={(e) => e.key === "Enter" && (window.location.hash = `/${href}`)}>
      <h3>{num} {name}</h3>
      <div className="case-q">{question}</div>
      <div className="case-result">{result ?? "Loading"}</div>
      <div className="case-note">{status && <Pill s={status} />} {note}</div>
    </div>
  );
}
