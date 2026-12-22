import type { Run } from "../../types";

const ORDER = ["passed", "failed", "error", "running", "skipped", "queued"] as const;

export default function Progress({ counts }: { counts: Run["counts"] }) {
  const total = ORDER.reduce((a, k) => a + (counts[k] ?? 0), 0);
  if (!total) return null;
  return (
    <div className="progress" title={ORDER.filter((k) => counts[k]).map((k) => `${counts[k]} ${k}`).join(", ")}>
      {ORDER.map((k) => (counts[k] ? <span key={k} className={`p-${k}`} style={{ width: `${(100 * counts[k]!) / total}%` }} /> : null))}
    </div>
  );
}
