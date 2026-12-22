import { useState } from "react";
import { api, ApiError } from "../../api";
import { Button, ErrorBox, Field, Modal } from "../../components/ui";
import { useAction } from "../../hooks";
import type { TestCase, UpdateDraftOut } from "../../types";
import DraftView from "./DraftView";
import { toInput } from "./TestEditor";

export default function AiUpdateModal({ test, onClose, onApplied }: { test: TestCase; onClose: () => void; onApplied: (t: TestCase) => void }) {
  const [instruction, setInstruction] = useState("");
  const [out, setOut] = useState<UpdateDraftOut | null>(null);
  const ask = useAction();
  const apply = useAction();

  const applyDraft = () =>
    out &&
    apply.run(async () => {
      const d = out.draft;
      try {
        onApplied(await api.tests.update(test.id, {
          title: d.title, priority: d.priority, tags: d.tags, description: d.description, acceptance_criteria: d.acceptance_criteria,
          steps: d.steps, expected: d.expected, base_version: out.base_version,
          change_note: `AI: ${instruction.trim()}`.slice(0, 500),
        }));
      } catch (e) {
        if (e instanceof ApiError && e.status === 409) throw new Error("The test changed while you were reviewing. Close this and ask again.");
        throw e;
      }
    });

  return (
    <Modal title="Update with AI" onClose={onClose} wide>
      <div className="stack">
        <Field label="What should change?">
          <textarea rows={3} value={instruction} onChange={(e) => setInstruction(e.target.value)} autoFocus
            placeholder="The button is now labelled 'Log in', and a 'Remember me' checkbox must be ticked first" />
        </Field>
        <div className="row gap-sm">
          <Button variant="primary" busy={ask.busy} disabled={!instruction.trim()} onClick={() => ask.run(async () => setOut(await api.llm.updateTest(test.id, instruction)))}>
            {out ? "Ask again" : "Propose changes"}
          </Button>
          {ask.busy && <span className="muted small">The local model can take a minute…</span>}
        </div>
        <ErrorBox error={ask.error || apply.error} />
        {out && (
          <>
            <div className="diff">
              <div className="diff-col">
                <h4>Current (v{test.version})</h4>
                <DraftView draft={toInput(test)} />
              </div>
              <div className="diff-col">
                <h4>Proposed by {out.model}</h4>
                <DraftView draft={out.draft} compare={toInput(test)} />
              </div>
            </div>
            <p className="muted small" style={{ margin: 0 }}>Highlighted parts changed. Applying saves a new version; changed steps clear the recorded replay.</p>
            <div className="row gap-sm">
              <Button variant="primary" onClick={applyDraft} busy={apply.busy}>Apply and save</Button>
              <Button variant="ghost" onClick={onClose}>Discard</Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}
