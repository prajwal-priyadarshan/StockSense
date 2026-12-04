import type { SkepticChallenge } from "../../types/api";

/** What the Skeptic holds against an analysis. */
export function SkepticPanel({ challenges }: { challenges: SkepticChallenge[] }) {
  if (challenges.length === 0) return <p className="muted">The Skeptic raised nothing.</p>;
  return (
    <ul className="card plain-list">
      {challenges.map((c, i) => (
        <li key={`${c.check}-${i}`}>
          <span className={`pill ${c.severity === "warning" ? "down" : "muted"}`}>
            {c.check === "model_review" ? "model advice" : c.severity}
          </span>{" "}
          {c.rationale}
        </li>
      ))}
    </ul>
  );
}
