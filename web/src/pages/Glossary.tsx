import { useState } from "react";
import { GLOSSARY, GROUPS } from "../glossary";

export default function Glossary() {
  const [q, setQ] = useState("");
  const match = (s: string) => s.toLowerCase().includes(q.trim().toLowerCase());
  return (
    <>
      <h1>Glossary</h1>
      <p className="subtitle">Every term used in the cases, in plain English. Underlined terms elsewhere show these on hover.</p>
      <input className="search" placeholder="Search terms…" value={q} onChange={(e) => setQ(e.target.value)} />
      {GROUPS.map((g) => {
        const items = Object.values(GLOSSARY).filter((e) => e.group === g && (match(e.term) || match(e.plain)));
        if (!items.length) return null;
        return (
          <section key={g}>
            <h2>{g}</h2>
            <div className="gloss-grid">
              {items.map((e) => (
                <div className="card" key={e.term}>
                  <b>{e.term}</b>
                  {e.plain}
                  {e.example && <i>e.g. {e.example}</i>}
                </div>
              ))}
            </div>
          </section>
        );
      })}
    </>
  );
}
