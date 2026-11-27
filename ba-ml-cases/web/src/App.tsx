import { useEffect, useState } from "react";
import { STEPS } from "./components";
import Overview from "./pages/Overview";
import NoShow from "./pages/NoShow";
import Offers from "./pages/Offers";
import CallCentre from "./pages/CallCentre";
import Glossary from "./pages/Glossary";
import About from "./pages/About";

const PAGES = {
  overview: { num: "00", label: "Overview", el: <Overview /> },
  noshow: { num: "01", label: "No-shows → overbooking", el: <NoShow /> },
  offers: { num: "02", label: "Upgrades & ancillary offers", el: <Offers /> },
  callcentre: { num: "03", label: "Call centre in disruption", el: <CallCentre /> },
  glossary: { num: "04", label: "Glossary", el: <Glossary /> },
  about: { num: "05", label: "About this project", el: <About /> },
} as const;
type PageKey = keyof typeof PAGES;

// URLs look like #/noshow/5 (case, tab number) so any screen can be shared as a link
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
          <div className="brand-kicker">ML case studies</div>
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
          <strong>Every answer, same order</strong>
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
