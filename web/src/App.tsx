import { useEffect, useState } from "react";
import { STEPS } from "./components";
import Overview from "./pages/Overview";
import Overbooking from "./pages/Overbooking";
import Offers from "./pages/Offers";
import CallCentre from "./pages/CallCentre";
import Glossary from "./pages/Glossary";
import About from "./pages/About";

const PAGES = {
  overview: { num: "00", label: "Overview", el: <Overview /> },
  overbooking: { num: "01", label: "Overbooking Optimiser", el: <Overbooking /> },
  offers: { num: "02", label: "Offer Recommender", el: <Offers /> },
  "call-centre": { num: "03", label: "Call Centre Staffing", el: <CallCentre /> },
  glossary: { num: "04", label: "Glossary", el: <Glossary /> },
  about: { num: "05", label: "About", el: <About /> },
} as const;
type PageKey = keyof typeof PAGES;

// URLs look like #/overbooking/5 (case, tab number) so any screen can be shared as a link
const fromHash = (): PageKey => {
  const h = window.location.hash.replace("#/", "").split("/")[0] as PageKey;
  return h in PAGES ? h : "overview";
};

export default function App() {
  const [page, setPage] = useState<PageKey>(fromHash);
  useEffect(() => {
    const on = () => setPage(fromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-kicker">Machine learning</div>
          <div className="brand-name">Airline operations</div>
        </div>
        <nav className="nav">
          {(Object.keys(PAGES) as PageKey[]).map((k) => (
            <button key={k} className={page === k ? "active" : ""} onClick={() => (window.location.hash = `/${k}`)}>
              <span className="nav-num">{PAGES[k].num}</span>{PAGES[k].label}
            </button>
          ))}
        </nav>
        <div className="steps">
          <strong>Each project covers</strong>
          <ol>{STEPS.map((s) => <li key={s}>{s}</li>)}</ol>
          Synthetic data with known ground truth. Figures are illustrative.
        </div>
      </aside>
      <main className="main">
        {/* key resets each page's tab state when switching cases */}
        <div key={page}>{PAGES[page].el}</div>
      </main>
    </div>
  );
}
