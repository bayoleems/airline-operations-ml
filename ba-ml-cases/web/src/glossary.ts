// Plain-English definitions for the jargon used across the three cases.
// Used by <Term> (hover tooltips) and the Glossary page.

export interface Entry { term: string; plain: string; example?: string; group: Group }
export type Group = "General ML" | "No-shows & overbooking" | "Offers" | "Call centre";

export const GLOSSARY: Record<string, Entry> = {
  // ---------- general
  baseline: { group: "General ML", term: "Baseline", plain: "What the business does today without the model. The model is only worth shipping if it beats this.", example: "Last week's call volume at the same hour." },
  feature: { group: "General ML", term: "Feature", plain: "An input the model uses to make its guess.", example: "Fare type, booking channel, days until departure." },
  gbm: { group: "General ML", term: "Gradient-boosted trees (GBM)", plain: "A standard model for table-shaped data: hundreds of small decision trees, each fixing the previous ones' mistakes. Strong default, little tuning." },
  timesplit: { group: "General ML", term: "Time-based split", plain: "Train on older data, test on newer data, the way the model will actually be used. A random split leaks the future into training." },
  leakage: { group: "General ML", term: "Leakage", plain: "Using information in training that won't exist when the decision is made. Makes the model look great in testing and fail in real life.", example: "Online check-in status doesn't exist 3 days before departure." },
  auc: { group: "General ML", term: "AUC", plain: "How well the model ranks cases from most to least likely. 0.5 is a coin flip, 1.0 is perfect. Says nothing about whether the probabilities themselves are right." },
  calibration: { group: "General ML", term: "Calibration", plain: "Whether the probabilities can be taken at face value: of all passengers given a 20% no-show chance, do about 20% actually not show?" },
  ece: { group: "General ML", term: "Calibration error", plain: "Average gap between predicted and actual rates. 0.01 means predictions are off by about one percentage point." },
  psi: { group: "General ML", term: "PSI (drift)", plain: "A number for how much an input's mix has changed since training. Under 0.1 is stable, 0.1–0.25 watch, above 0.25 act.", example: "The share of bookings from travel agents doubled." },
  drift: { group: "General ML", term: "Drift", plain: "The world changes after training, so the model's view gets out of date. Monitoring exists to catch it." },
  holdout: { group: "General ML", term: "Holdout / A/B test", plain: "Keep a slice of flights or customers on the old method and compare. The only honest proof the model makes money." },
  retire: { group: "General ML", term: "Retirement criteria", plain: "Rules agreed up front for when to retrain, fall back to the old method, or switch the model off." },

  // ---------- no-shows
  noshow: { group: "No-shows & overbooking", term: "No-show", plain: "A passenger with a booking who doesn't turn up for the flight." },
  overbooking: { group: "No-shows & overbooking", term: "Overbooking", plain: "Selling more seats than the plane has, because some people won't show up." },
  authorisation: { group: "No-shows & overbooking", term: "Authorisation level", plain: "The maximum number of bookings allowed for a cabin. Capacity plus the overbooking allowance.", example: "150 seats, authorisation 168 → up to 18 extra bookings." },
  spoilage: { group: "No-shows & overbooking", term: "Spoilage", plain: "A seat that flies empty even though someone would have bought it. Lost revenue." },
  deniedboarding: { group: "No-shows & overbooking", term: "Denied boarding", plain: "More people turn up than there are seats, so someone is bumped. Costs compensation, a hotel, rebooking and goodwill." },
  uk261: { group: "No-shows & overbooking", term: "UK/EU261", plain: "The regulation that sets cash compensation for denied boarding, cancellations and long delays." },
  poissonbinomial: { group: "No-shows & overbooking", term: "Show-up distribution", plain: "Each passenger has their own chance of turning up. Combining them gives the odds of exactly 140, 141, 142… people showing. (The maths name is a Poisson-binomial distribution.)" },
  rm: { group: "No-shows & overbooking", term: "Revenue Management (RM)", plain: "The team and system that set prices and seat limits to earn the most from each flight." },

  // ---------- offers
  ancillary: { group: "Offers", term: "Ancillary", plain: "Anything sold on top of the ticket: seats, bags, lounge, Fast Track, upgrades." },
  takerate: { group: "Offers", term: "Take rate", plain: "Share of people shown an offer who buy it." },
  displacement: { group: "Offers", term: "Displacement cost", plain: "Selling a cheap upgrade into a seat someone else would have paid full price for. The upgrade's real profit is its price minus this." },
  loadfactor: { group: "Offers", term: "Load factor", plain: "How full a cabin is. 90% load factor = 9 of every 10 seats sold." },
  propensity: { group: "Offers", term: "Propensity (logged)", plain: "The probability the old system had of showing that offer. Recording it lets us fairly test a new policy on old data." },
  exploration: { group: "Offers", term: "Exploration slice", plain: "A small share of sessions shown a random eligible offer, so we keep learning about offers the model wouldn't pick." },
  ips: { group: "Offers", term: "Offline evaluation (IPS)", plain: "Estimating how a new policy would have done using past logs, by re-weighting the sessions where it would have made the same choice. Inverse propensity scoring." },
  incrementality: { group: "Offers", term: "Incrementality", plain: "Extra sales the offer caused, not sales that would have happened anyway (for example, a bag bought later at the airport)." },

  // ---------- call centre
  wape: { group: "Call centre", term: "WAPE", plain: "Forecast error as a share of total volume: total |actual − forecast| ÷ total actual. 10% means off by about one call in ten." },
  quantile: { group: "Call centre", term: "P90 / quantile forecast", plain: "A cautious forecast: actual calls should come in below it 90% of the time. Staffing to P90 costs more but rarely leaves you short." },
  coverage: { group: "Call centre", term: "Interval coverage", plain: "How often actual calls land between the P10 and P90 forecasts. It should be about 80%." },
  servicelevel: { group: "Call centre", term: "Service level", plain: "Share of calls answered within a target time. Here: 80% within 60 seconds." },
  aht: { group: "Call centre", term: "Handle time (AHT)", plain: "Average minutes an agent spends per call. Rebooking calls during disruption take much longer." },
  erlangc: { group: "Call centre", term: "Erlang C", plain: "The standard call-centre formula that turns calls per hour and handle time into the number of agents needed to hit the service level." },
  shrinkage: { group: "Call centre", term: "Shrinkage", plain: "Paid time agents can't take calls: breaks, training, sickness. With 30% shrinkage you roster 10 people to get 7 on the phones." },
  seasonalnaive: { group: "Call centre", term: "Seasonal naive", plain: "Forecast = the same hour last week. Simple, and good on normal days, but blind to this week's disruption." },
  structuralbreak: { group: "Call centre", term: "Structural break", plain: "A process change that permanently shifts the pattern, so history stops being a good guide.", example: "App self-rebooking launched, so fewer people phone." },
  wfm: { group: "Call centre", term: "Workforce Management (WFM)", plain: "The team that plans rosters and decides when to call in extra agents." },
};

export type TermKey = keyof typeof GLOSSARY;
export const GROUPS: Group[] = ["General ML", "No-shows & overbooking", "Offers", "Call centre"];
