import { useEffect, useState } from "react";
import { STEPS } from "./components";
import Overview from "./pages/Overview";
import NoShow from "./pages/NoShow";
import Offers from "./pages/Offers";
import CallCentre from "./pages/CallCentre";
import Glossary from "./pages/Glossary";

const PAGES = {
  overview: { label: "Overview: the answer structure", el: <Overview /> },
  noshow: { label: "1 · No-shows → overbooking", el: <NoShow /> },
  offers: { label: "2 · Upgrade & ancillary offers", el: <Offers /> },
  callcentre: { label: "3 · Call-centre demand in disruption", el: <CallCentre /> },
  glossary: { label: "Glossary: plain-English terms", el: <Glossary /> },
} as const;
type PageKey = keyof typeof PAGES;

const fromHash = (): PageKey => {
  const h = window.location.hash.replace("#/", "") as PageKey;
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
        <div className="brand">✈︎ Airline ML case studies</div>
        <nav className="nav">
          {(Object.keys(PAGES) as PageKey[]).map((k) => (
            <button key={k} className={page === k ? "active" : ""} onClick={() => (window.location.hash = `/${k}`)}>
              {PAGES[k].label}
            </button>
          ))}
        </nav>
        <div className="steps">
          <strong>Every answer, same order</strong>
          <ol>{STEPS.map((s) => <li key={s}>{s}</li>)}</ol>
          All data is synthetic, generated with known ground truth. Numbers are illustrative.
        </div>
      </aside>
      <main className="main">
        {/* key resets each page's tab state when switching cases */}
        <div key={page}>{PAGES[page].el}</div>
      </main>
    </div>
  );
}
