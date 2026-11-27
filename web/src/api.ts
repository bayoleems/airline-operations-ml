// Thin typed client for the Python API (api/server.py).

export type Row = Record<string, string | number | boolean | null>;
export type Status = "ok" | "watch" | "action" | "na";
export interface Criterion { check: string; threshold: string; now: string; status: Status }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* not JSON */ }
    throw new Error(`${res.status}: ${typeof detail === "string" ? detail : JSON.stringify(detail)}`);
  }
  return res.json() as Promise<T>;
}

export const get = <T,>(path: string) => request<T>(path);
export const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

// ---------- P1
export interface ModelMetrics { auc: number; log_loss: number; brier: number; ece: number; compartment_mae_noshows: number }
export interface OverbookingSummary {
  n: { train: number; test: number; live: number; flights: number };
  flights: number; compartments: number; bookings: number;
  metrics: { baseline: ModelMetrics; model: ModelMetrics };
  costs: { none: number; baseline: number; model: number; saving_per_1k_flights: number };
  denied_per_10k: { baseline: number; model: number };
  empty: { baseline: number; model: number };
  economics: { haul: string; cabin: string; spoil: number; db: number }[];
  calibration: { baseline: { predicted: number; observed: number }[]; model: { predicted: number; observed: number }[] };
  importance: { feature: string; importance: number }[];
  monthly: { ym: string; actual: number; predicted: number; baseline: number; ota_share: number }[];
  drift: { feature: string; psi: number; status: string }[];
  sample: Row[];
  criteria: Criterion[];
}
export interface FlightOption { flight_id: number; cabin: string; haul: string; capacity: number; demand: number; label: string; db_cost: number; spoil_cost: number }
export interface FlightRecommendation {
  capacity: number; haul: string; cabin: string; db_cost: number; spoil_cost: number;
  k_model: number; k_baseline: number; expected_noshows: number; expected_denied: number; expected_empty: number;
  p_any_denied: number; flex_share: number; mean_p_model: number; mean_p_baseline: number;
  curve: { k: number; accepted: number; exp_cost: number; exp_cost_baseline: number }[];
  distribution: { shows: number; p: number }[];
  risky: Row[];
  actual: { model: { shows: number }; baseline: { shows: number } };
}

// ---------- P2
export interface PolicyEval { policy: string; ips: number; snips: number; matches: number; true_margin_per_session: number; true_accept_rate: number }
export interface OffersSummary {
  n: { train: number; test: number };
  overall: { auc: number; ece: number };
  lift: number; rule: PolicyEval; ml: PolicyEval;
  evals: PolicyEval[];
  per_offer: { offer: string; label: string; impressions: number; accept_rate: number; predicted: number; auc: number; avg_margin_if_sold: number }[];
  mix: Row[];
  weekly: { week: string; actual: number; predicted: number; sessions: number }[];
  drift: { feature: string; psi: number; status: string }[];
  catalog: { offer: string; short: number; long: number }[];
  sample: Row[];
  criteria: Criterion[];
}
export interface Customer {
  tier: string; haul: string; cabin: string; fare_family: string; party_size: number; sat_night_stay: number;
  lead_days: number; days_to_departure: number; has_seat: number; past_ancillary_spend: number; device: string; premium_load_factor: number;
}
export interface ScoredOffer { key: string; offer: string; p_accept: number; margin: number; expected: number; status: string; price: number }
export interface OfferScores { offers: ScoredOffer[]; top: (ScoredOffer & { reason: string }) | null }

// ---------- P3
export interface Accuracy { wape_baseline: number; wape_model: number; wape_baseline_disrupted: number; wape_model_disrupted: number; p10_p90_coverage: number; disrupted_share_of_hours: number }
export interface CallCentreSummary {
  n: { train: number; test: number; live: number; events: number };
  acc_test: Accuracy; acc_live: Accuracy;
  staffing: { policy: string; agent_hours: number; cost_gbp: number; "hours_meeting_SL_%": number; "disrupted_hours_meeting_SL_%": number; calls_waiting_over_60s: number; calls_waiting_over_60s_disrupted: number }[];
  monthly: { ym: string; wape_model: number; wape_baseline: number; bias_pct_disrupted: number | null; disrupted_hours: number | null }[];
  drift: { feature: string; psi: number; status: string }[];
  events: { id: number; start: string; type: string; cancelled_pax: number; label: string }[];
  sample: Row[];
  params: { sl_target: number; sl_seconds: number; shrinkage: number; cost_per_agent_hour: number };
  criteria: Criterion[];
}
export interface DisruptionReplay {
  start: string; type: string; cancelled_pax: number; short_baseline: number; short_model: number;
  series: { ts: string; calls: number; model: number; p10: number; p90: number; baseline: number; cancel_pax: number; need_actual: number; need_baseline: number; need_model: number }[];
}
export interface WhatIfInput { date: string; hour: number; pax: number; spread: number; aht_mult: number }
export interface WhatIfResult {
  extra_calls: number; peak_calls: number; peak_calls_normal: number; peak_extra_agents: number;
  extra_rostered_hours: number; overtime_cost: number; first_gap: string | null; peak_gap_at: string | null;
  range: { min: string; max: string };
  series: { ts: string; calls_normal: number; calls_scenario: number; p90_scenario: number; agents_normal: number; agents_scenario: number; extra_agents: number }[];
}
