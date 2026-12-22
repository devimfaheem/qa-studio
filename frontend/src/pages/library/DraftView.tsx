import { Badge } from "../../components/ui";
import type { TestCaseIn } from "../../types";

/** Read-only view of a test's content. With `compare`, highlights what differs from it. */
export default function DraftView({ draft, compare }: { draft: Partial<TestCaseIn>; compare?: Partial<TestCaseIn> }) {
  const diff = (a: unknown, b: unknown) => compare !== undefined && JSON.stringify(a ?? null) !== JSON.stringify(b ?? null);
  const mark = (changed: boolean) => (changed ? "changed" : undefined);
  const steps = draft.steps ?? [];
  const expected = draft.expected ?? [];
  return (
    <div className="stack-sm">
      <div className={mark(diff(draft.title, compare?.title))} style={{ fontWeight: 600 }}>{draft.title}</div>
      <div className="row gap-sm wrap">
        {draft.priority && <span className={mark(diff(draft.priority, compare?.priority))}><Badge kind={draft.priority} /></span>}
        <span className={`small muted ${mark(diff(draft.tags, compare?.tags)) ?? ""}`}>
          {(draft.tags ?? []).map((t) => `#${t}`).join(" ") || "no tags"}
        </span>
      </div>
      {draft.description && (
        <div className={mark(diff(draft.description, compare?.description))}>{draft.description}</div>
      )}
      {draft.acceptance_criteria && (
        <div className={`small muted ${mark(diff(draft.acceptance_criteria, compare?.acceptance_criteria)) ?? ""}`}>{draft.acceptance_criteria}</div>
      )}
      <div>
        <div className="field-label">Steps</div>
        <ol>
          {steps.map((s, i) => (
            <li key={i}><span className={mark(diff(s, compare?.steps?.[i]))}>{s}</span></li>
          ))}
        </ol>
      </div>
      <div>
        <div className="field-label">Expected</div>
        <ul>
          {expected.map((s, i) => (
            <li key={i}><span className={mark(!(compare?.expected ?? []).includes(s) && compare !== undefined)}>{s}</span></li>
          ))}
        </ul>
      </div>
    </div>
  );
}
