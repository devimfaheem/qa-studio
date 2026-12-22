import { useMemo, useState } from "react";
import { useRevealOnPhone } from "../../hooks";
import { api } from "../../api";
import { Badge, Button, Card, Empty, ErrorBox } from "../../components/ui";
import { go, useAction, useLoad } from "../../hooks";
import FolderTree from "./FolderTree";
import GenerateModal from "./GenerateModal";
import TestEditor from "./TestEditor";
import { FolderOptions, flatten, type Scope } from "./folders";

export default function Library() {
  const tree = useLoad(() => api.folders.tree(), []);
  const folders = useMemo(() => flatten(tree.data ?? []), [tree.data]);
  const [scope, setScope] = useState<Scope>({ kind: "all" });
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [selectedId, setSelectedId] = useState<number | "new" | null>(null);
  const [checked, setChecked] = useState<Set<number>>(new Set());
  const [generating, setGenerating] = useState(false);
  const bulk = useAction();
  const detail = useRevealOnPhone(selectedId);

  const filter = {
    ...(scope.kind === "folder" ? { folder_id: scope.id } : scope.kind === "unfiled" ? { unfiled: true } : {}),
    status: status || undefined,
    q: q.trim() || undefined,
  };
  const tests = useLoad(() => api.tests.list(filter), [JSON.stringify(filter)]);
  const scopeFolderId = scope.kind === "folder" ? scope.id : null;
  const scopeName = scope.kind === "all" ? "All tests" : scope.kind === "unfiled" ? "Unfiled" : folders.find((f) => f.id === scope.id)?.path ?? "Folder";

  const changeScope = (s: Scope) => {
    setScope(s);
    setChecked(new Set());
  };
  const toggle = (id: number) =>
    setChecked((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  const allChecked = !!tests.data?.length && tests.data.every((t) => checked.has(t.id));

  const moveTo = (value: string) => {
    if (!value) return;
    const target = value === "none" ? null : Number(value);
    bulk.run(async () => {
      await api.tests.move([...checked], target);
      setChecked(new Set());
      await tests.reload();
    });
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Test Library</h1>
          <div className="page-sub">Write tests yourself, or generate drafts from acceptance criteria and review them before saving.</div>
        </div>
        <div className="row gap-sm">
          <Button onClick={() => setGenerating(true)}>Generate with AI</Button>
          <Button variant="primary" onClick={() => setSelectedId("new")}>New test</Button>
        </div>
      </div>
      <ErrorBox error={tree.error} />
      <div className="split split-3">
        <div className="side">
        <FolderTree tree={tree.data ?? []} scope={scope} onScope={changeScope} onChanged={() => { tree.reload(); tests.reload(); }} />

        <Card className="flush" title={scopeName}>
          <div className="stack-sm card-pad">
            <div className="row gap-sm">
              <input placeholder="Search titles" value={q} onChange={(e) => setQ(e.target.value)} />
              <select value={status} onChange={(e) => setStatus(e.target.value)} style={{ width: 136, flexShrink: 0 }}>
                <option value="">Any status</option>
                <option value="draft">Draft</option>
                <option value="approved">Approved</option>
                <option value="archived">Archived</option>
              </select>
            </div>
            {checked.size > 0 && (
              <div className="row gap-sm wrap">
                <span className="small muted">{checked.size} selected</span>
                <Button size="sm" variant="primary" onClick={() => go(`/runs/new?tests=${[...checked].join(",")}`)}>Run</Button>
                <select value="" onChange={(e) => moveTo(e.target.value)} style={{ width: 150, padding: "3px 6px" }} disabled={bulk.busy}>
                  <option value="">Move to…</option>
                  <option value="none">Unfiled</option>
                  <FolderOptions folders={folders} />
                </select>
                <button className="link-btn small" onClick={() => setChecked(new Set())}>Clear</button>
              </div>
            )}
            <ErrorBox error={tests.error || bulk.error} />
          </div>
          {tests.data && tests.data.length > 0 && (
            <label className="row gap-sm small muted" style={{ padding: "0 18px 4px" }}>
              <input
                type="checkbox"
                checked={allChecked}
                onChange={() => setChecked(allChecked ? new Set() : new Set(tests.data!.map((t) => t.id)))}
              />
              Select all
            </label>
          )}
          <div className="list card-list scroll-list">
            {tests.data?.length === 0 && (
              <Empty title="No tests here">{q || status ? "Nothing matches the filter." : "Create one, or generate drafts with AI."}</Empty>
            )}
            {tests.data?.map((t) => (
              <div key={t.id} className={`list-item ${selectedId === t.id ? "selected" : ""}`} onClick={() => setSelectedId(t.id)}>
                <input type="checkbox" checked={checked.has(t.id)} onClick={(e) => e.stopPropagation()} onChange={() => toggle(t.id)} />
                <div className="grow">
                  <div className="list-item-title" title={t.title}>{t.title}</div>
                  <div className="row gap-sm wrap small muted">
                    <span>{t.steps.length} step{t.steps.length === 1 ? "" : "s"}</span>
                    {t.has_replay && <span title="Has a recorded replay">● recorded</span>}
                    {t.tags.slice(0, 3).map((g) => <span key={g}>#{g}</span>)}
                  </div>
                </div>
                <Badge kind={t.status} />
              </div>
            ))}
          </div>
        </Card>

        </div>

        <div ref={detail}>
          {selectedId == null ? (
            <Card><Empty title="Select a test">Pick a test to edit it, or create a new one.</Empty></Card>
          ) : (
            <TestEditor
              key={String(selectedId)}
              testId={selectedId === "new" ? null : selectedId}
              defaultFolder={scopeFolderId}
              folders={folders}
              onSaved={(t) => {
                setSelectedId(t.id);
                tests.reload();
              }}
              onDeleted={() => {
                setSelectedId(null);
                tests.reload();
              }}
            />
          )}
        </div>
      </div>
      {generating && (
        <GenerateModal
          folderId={scopeFolderId}
          folders={folders}
          existingTitles={tests.data?.map((t) => t.title) ?? []}
          onClose={() => setGenerating(false)}
          onSaved={() => {
            setGenerating(false);
            tests.reload();
          }}
        />
      )}
    </>
  );
}
