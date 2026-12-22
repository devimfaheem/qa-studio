import { useEffect, useState } from "react";
import { api } from "../../api";
import { Button, ErrorBox, Field, ListEditor, Modal, TagInput } from "../../components/ui";
import { useAction } from "../../hooks";
import type { Application, TestCaseIn } from "../../types";
import DraftView from "./DraftView";
import { FolderOptions, type FlatFolder } from "./folders";

interface Draft {
  test: TestCaseIn;
  include: boolean;
  editing: boolean;
}

interface Props {
  folderId: number | null;
  folders: FlatFolder[];
  existingTitles: string[];
  onClose: () => void;
  onSaved: () => void;
}

export default function GenerateModal({ folderId, folders, existingTitles, onClose, onSaved }: Props) {
  const [criteria, setCriteria] = useState("");
  const [folder, setFolder] = useState<number | null>(folderId);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [apps, setApps] = useState<Application[]>([]);
  const [appId, setAppId] = useState<number | null>(null);
  const [model, setModel] = useState("");
  const gen = useAction();
  const save = useAction();

  useEffect(() => {
    api.apps.list().then((list) => {
      setApps(list);
      setAppId(list[0]?.id ?? null);
    }).catch(() => setApps([]));
  }, []);

  const add = (out: { model: string; drafts: TestCaseIn[] }) => {
    setModel(out.model);
    setDrafts((d) => [...d, ...out.drafts.map((test) => ({ test, include: true, editing: false }))]);
  };
  const update = (i: number, patch: Partial<Draft>) => setDrafts((d) => d.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const updateTest = (i: number, patch: Partial<TestCaseIn>) => update(i, { test: { ...drafts[i].test, ...patch } });

  const generate = () =>
    gen.run(async () => {
      setDrafts([]);
      add(await api.llm.generate({ acceptance_criteria: criteria, application_id: appId, folder_id: folder }));
    });
  const edgeCases = () =>
    gen.run(async () =>
      add(await api.llm.edgeCases({
        acceptance_criteria: criteria, application_id: appId, folder_id: folder,
        existing_titles: [...existingTitles, ...drafts.map((d) => d.test.title)],
      })),
    );

  const chosen = drafts.filter((d) => d.include);
  const saveAll = () =>
    save.run(async () => {
      for (const d of chosen) {
        await api.tests.create({
          ...d.test,
          folder_id: folder,
          status: "draft",
          steps: d.test.steps.filter((s) => s.trim()),
          expected: d.test.expected.filter((s) => s.trim()),
        });
      }
      onSaved();
    });

  return (
    <Modal title="Generate tests with AI" onClose={onClose} wide>
      <div className="stack">
        <Field label="Acceptance criteria" hint="Paste the user story or criteria. Never paste real passwords; tests use <username> / <password>.">
          <textarea rows={5} value={criteria} onChange={(e) => setCriteria(e.target.value)} autoFocus
            placeholder={"As a shopper I can sign in with email and password.\n- Wrong password shows 'Invalid email or password'\n- Success goes to the dashboard"} />
        </Field>
        <div className="row gap wrap" style={{ alignItems: "flex-end" }}>
          <Field label="Application (its start page is read)">
            <select value={appId ?? ""} onChange={(e) => setAppId(e.target.value ? Number(e.target.value) : null)} style={{ minWidth: 180 }}>
              <option value="">None</option>
              {apps.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </Field>
          <Field label="Save into">
            <select value={folder ?? ""} onChange={(e) => setFolder(e.target.value ? Number(e.target.value) : null)} style={{ minWidth: 180 }}>
              <option value="">Unfiled</option>
              <FolderOptions folders={folders} />
            </select>
          </Field>
          <Button variant="primary" onClick={generate} busy={gen.busy} disabled={!criteria.trim()}>
            {drafts.length ? "Regenerate" : "Generate"}
          </Button>
          {drafts.length > 0 && <Button onClick={edgeCases} busy={gen.busy}>Add an edge case</Button>}
          {gen.busy && <span className="muted small">The local model can take a minute…</span>}
        </div>
        <ErrorBox error={gen.error || save.error} />

        {model && !gen.busy && !drafts.length && (
          <div className="muted small">The model returned nothing usable. Add more detail to the criteria and try again.</div>
        )}

        {drafts.length > 0 && (
          <>
            <div className="row gap-sm">
              <strong>{drafts.length} draft{drafts.length === 1 ? "" : "s"}</strong>
              <span className="muted small">from {model}. Untick what you don't want; edit anything before saving.</span>
            </div>
            <div className="stack-sm">
              {drafts.map((d, i) => (
                <div key={i} className={`draft ${d.include ? "" : "off"}`}>
                  <div className="row gap-sm" style={{ alignItems: "flex-start" }}>
                    <input type="checkbox" checked={d.include} onChange={(e) => update(i, { include: e.target.checked })} style={{ marginTop: 3 }} />
                    <div className="grow">
                      {d.editing ? (
                        <div className="stack-sm">
                          <input value={d.test.title} onChange={(e) => updateTest(i, { title: e.target.value })} />
                          <textarea rows={3} value={d.test.description ?? ""} placeholder="Description"
                            onChange={(e) => updateTest(i, { description: e.target.value })} />
                          <TagInput tags={d.test.tags} onChange={(tags) => updateTest(i, { tags })} />
                          <ListEditor items={d.test.steps} onChange={(steps) => updateTest(i, { steps })} placeholder="Step" />
                          <ListEditor items={d.test.expected} onChange={(expected) => updateTest(i, { expected })} placeholder="Expected result" numbered={false} />
                        </div>
                      ) : (
                        <DraftView draft={d.test} />
                      )}
                    </div>
                    <Button size="sm" variant="ghost" onClick={() => update(i, { editing: !d.editing })}>{d.editing ? "Done" : "Edit"}</Button>
                  </div>
                </div>
              ))}
            </div>
            <div className="row gap-sm">
              <Button variant="primary" onClick={saveAll} busy={save.busy} disabled={!chosen.length}>
                Save {chosen.length} as draft{chosen.length === 1 ? "" : "s"}
              </Button>
              <Button variant="ghost" onClick={onClose}>Cancel</Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}
