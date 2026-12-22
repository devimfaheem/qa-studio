import { useEffect, useState } from "react";
import { api, ApiError } from "../../api";
import { Badge, Button, Card, ErrorBox, Field, ListEditor, TagInput } from "../../components/ui";
import { useAction } from "../../hooks";
import type { TestCase, TestCaseIn } from "../../types";
import AiUpdateModal from "./AiUpdateModal";
import VersionsModal from "./VersionsModal";
import { FolderOptions, type FlatFolder } from "./folders";

interface Props {
  testId: number | null;
  defaultFolder: number | null;
  folders: FlatFolder[];
  onSaved: (t: TestCase) => void;
  onDeleted: () => void;
}

const blank = (folder_id: number | null): TestCaseIn => ({
  title: "", folder_id, status: "draft", priority: "medium", tags: [],
  description: "", acceptance_criteria: "", steps: [""], expected: [""],
});

export const toInput = (t: TestCase): TestCaseIn => ({
  title: t.title, folder_id: t.folder_id, status: t.status, priority: t.priority, tags: t.tags,
  description: t.description ?? "", acceptance_criteria: t.acceptance_criteria ?? "", steps: t.steps, expected: t.expected,
});

const clean = (f: TestCaseIn): TestCaseIn => ({
  ...f,
  title: f.title.trim(),
  steps: f.steps.map((s) => s.trim()).filter(Boolean),
  expected: f.expected.map((s) => s.trim()).filter(Boolean),
  description: f.description?.trim() || null,
  acceptance_criteria: f.acceptance_criteria?.trim() || null,
});

export default function TestEditor({ testId, defaultFolder, folders, onSaved, onDeleted }: Props) {
  const [test, setTest] = useState<TestCase | null>(null);
  const [form, setForm] = useState<TestCaseIn>(blank(defaultFolder));
  const [note, setNote] = useState("");
  const [stale, setStale] = useState(false);
  const [modal, setModal] = useState<"ai" | "history" | null>(null);
  const load = useAction();
  const save = useAction();

  const apply = (t: TestCase) => {
    setTest(t);
    setForm(toInput(t));
    setNote("");
    setStale(false);
  };

  useEffect(() => {
    if (testId != null) load.run(async () => apply(await api.tests.get(testId)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [testId]);

  const dirty = test ? JSON.stringify(clean(form)) !== JSON.stringify(clean(toInput(test))) : true;
  const set = <K extends keyof TestCaseIn>(k: K, v: TestCaseIn[K]) => setForm((f) => ({ ...f, [k]: v }));

  const submit = () =>
    save.run(async () => {
      const body = clean(form);
      if (!body.title) throw new Error("Title is required");
      try {
        const t = test
          ? await api.tests.update(test.id, { ...body, base_version: test.version, change_note: note.trim() || undefined })
          : await api.tests.create(body);
        apply(t);
        onSaved(t);
      } catch (e) {
        if (e instanceof ApiError && e.status === 409) setStale(true);
        throw e;
      }
    });

  if (testId != null && !test) {
    return <Card><ErrorBox error={load.error} />{!load.error && <div className="muted">Loading…</div>}</Card>;
  }

  return (
    <Card
      title={test ? <span className="row gap-sm">Edit test <span className="muted small">v{test.version}</span></span> : "New test"}
      actions={
        test && (
          <>
            <Button size="sm" onClick={() => setModal("ai")} disabled={dirty}>Update with AI</Button>
            <Button size="sm" onClick={() => setModal("history")}>History</Button>
          </>
        )
      }
    >
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <ErrorBox error={save.error} onClose={() => save.setError(null)} />
        {stale && test && (
          <div className="alert alert-warn">
            Someone else changed this test since you opened it.
            <button type="button" className="link-btn right" onClick={() => load.run(async () => apply(await api.tests.get(test.id)))}>
              Load latest (drops your edits)
            </button>
          </div>
        )}
        <Field label="Title">
          <input value={form.title} onChange={(e) => set("title", e.target.value)} placeholder="Login with valid credentials" required />
        </Field>
        <div className="grid-3">
          <Field label="Status">
            <select value={form.status} onChange={(e) => set("status", e.target.value as TestCaseIn["status"])}>
              <option value="draft">Draft</option>
              <option value="approved">Approved</option>
              <option value="archived">Archived (skipped by runs)</option>
            </select>
          </Field>
          <Field label="Priority">
            <select value={form.priority} onChange={(e) => set("priority", e.target.value as TestCaseIn["priority"])}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </Field>
          <Field label="Folder">
            <select value={form.folder_id ?? ""} onChange={(e) => set("folder_id", e.target.value ? Number(e.target.value) : null)}>
              <option value="">Unfiled</option>
              <FolderOptions folders={folders} />
            </select>
          </Field>
        </div>
        <Field label="Tags" hint="Comma separated">
          <TagInput tags={form.tags} onChange={(t) => set("tags", t)} />
        </Field>
        <Field label="Description" hint="What is tested, why it matters and the preconditions.">
          <textarea rows={4} value={form.description ?? ""} onChange={(e) => set("description", e.target.value)} />
        </Field>
        <Field label="Acceptance criteria">
          <textarea rows={3} value={form.acceptance_criteria ?? ""} onChange={(e) => set("acceptance_criteria", e.target.value)} />
        </Field>
        <Field label="Steps" hint={<>One action per step. Use <code>&lt;username&gt;</code> / <code>&lt;password&gt;</code> for the run's login.</>}>
          <ListEditor items={form.steps} onChange={(v) => set("steps", v)} placeholder="Click the Sign in button" />
        </Field>
        <Field label="Expected results" hint={<>Checked by code when written as <code>Page shows "…"</code> or <code>URL contains "…"</code>.</>}>
          <ListEditor items={form.expected} onChange={(v) => set("expected", v)} placeholder='Page shows "Welcome, Alice"'  numbered={false} />
        </Field>
        {test && (
          <Field label="Change note (optional)">
            <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="What changed and why" />
          </Field>
        )}
        <div className="row gap-sm wrap">
          <Button type="submit" variant="primary" busy={save.busy} disabled={!dirty && !!test}>
            {test ? "Save" : "Create test"}
          </Button>
          {test && dirty && <Button type="button" variant="ghost" onClick={() => apply(test)}>Discard changes</Button>}
          {test && (
            <Button
              type="button"
              variant="danger"
              className="right"
              onClick={() =>
                confirm(`Delete "${test.title}"? This can't be undone.`) &&
                save.run(async () => {
                  try {
                    await api.tests.remove(test.id);
                  } catch (e) {
                    if (e instanceof ApiError && e.status === 409) throw new Error("This test has run results. Archive it instead.");
                    throw e;
                  }
                  onDeleted();
                })
              }
            >
              Delete
            </Button>
          )}
        </div>
        {test && <ReplayInfo test={test} onChange={apply} />}
      </form>
      {modal === "ai" && test && (
        <AiUpdateModal
          test={test}
          onClose={() => setModal(null)}
          onApplied={(t) => {
            apply(t);
            onSaved(t);
            setModal(null);
          }}
        />
      )}
      {modal === "history" && test && (
        <VersionsModal
          test={test}
          onClose={() => setModal(null)}
          onRestored={(t) => {
            apply(t);
            onSaved(t);
            setModal(null);
          }}
        />
      )}
    </Card>
  );
}

function ReplayInfo({ test, onChange }: { test: TestCase; onChange: (t: TestCase) => void }) {
  const act = useAction();
  return (
    <div className="row gap-sm small muted" style={{ borderTop: "1px solid var(--border)", paddingTop: 10 }}>
      {test.has_replay ? (
        <>
          <Badge kind="replay">recorded</Badge>
          <span>Next run replays the recorded actions without the LLM.</span>
          <Button type="button" size="sm" className="right" busy={act.busy} onClick={() => act.run(async () => onChange(await api.tests.clearReplay(test.id)))}>
            Clear recording
          </Button>
        </>
      ) : (
        <>
          <Badge kind="agent">not recorded</Badge>
          <span>Next run uses the LLM agent. A pass records the actions for replay.</span>
        </>
      )}
      <ErrorBox error={act.error} />
    </div>
  );
}
