import { useEffect, useMemo, useState } from "react";
import { api } from "../../api";
import { Button, Card, Empty, ErrorBox, Field } from "../../components/ui";
import { useAction, useLoad } from "../../hooks";
import { FolderOptions, flatten } from "../library/folders";

type Scope = "all" | "folder" | "tests";

export default function NewRun({ preselected, onStarted }: { preselected: number[]; onStarted: (id: number) => void }) {
  const apps = useLoad(() => api.apps.list(), []);
  const tree = useLoad(() => api.folders.tree(), []);
  const tests = useLoad(() => api.tests.list({}), []);
  const folders = useMemo(() => flatten(tree.data ?? []), [tree.data]);

  const [appId, setAppId] = useState<number | null>(null);
  const [credId, setCredId] = useState<number | null>(null);
  const [scope, setScope] = useState<Scope>(preselected.length ? "tests" : "all");
  const [folderId, setFolderId] = useState<number | null>(null);
  const [picked, setPicked] = useState<Set<number>>(new Set(preselected));
  const [filter, setFilter] = useState("");
  const [force, setForce] = useState(false);
  const creds = useLoad(() => (appId ? api.apps.credentials(appId) : Promise.resolve([])), [appId]);
  const start = useAction();

  useEffect(() => {
    if (appId == null && apps.data?.length) setAppId(apps.data[0].id);
  }, [apps.data, appId]);
  useEffect(() => {
    setCredId(creds.data?.[0]?.id ?? null);
  }, [creds.data]);

  const active = (tests.data ?? []).filter((t) => t.status !== "archived");
  const shown = active.filter((t) => t.title.toLowerCase().includes(filter.toLowerCase()));
  const toggle = (id: number) =>
    setPicked((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  const canStart = appId != null && (scope === "all" ? active.length > 0 : scope === "folder" ? folderId != null : picked.size > 0);

  const submit = () =>
    start.run(async () => {
      const run = await api.runs.create({
        application_id: appId!,
        credential_id: credId,
        force_agent: force,
        ...(scope === "all" ? { all: true } : scope === "folder" ? { folder_id: folderId! } : { test_case_ids: [...picked] }),
      });
      onStarted(run.id);
    });

  if (apps.data?.length === 0) {
    return <Card><Empty title="No applications">Add an application first, under <a href="#/apps">Applications</a>.</Empty></Card>;
  }

  return (
    <Card title="New run">
      <div className="stack">
        <ErrorBox error={apps.error || tests.error || start.error} />
        <div className="grid-2">
          <Field label="Application">
            <select value={appId ?? ""} onChange={(e) => setAppId(Number(e.target.value))}>
              {apps.data?.map((a) => <option key={a.id} value={a.id}>{a.name} ({a.environment})</option>)}
            </select>
          </Field>
          <Field label="Log in as" hint={creds.data?.length === 0 ? "No credentials for this app; tests run logged out." : undefined}>
            <select value={credId ?? ""} onChange={(e) => setCredId(e.target.value ? Number(e.target.value) : null)}>
              <option value="">No credential</option>
              {creds.data?.map((c) => <option key={c.id} value={c.id}>{c.label} ({c.username})</option>)}
            </select>
          </Field>
        </div>

        <Field label="Tests">
          <div className="row gap wrap">
            {(["all", "folder", "tests"] as Scope[]).map((s) => (
              <label key={s} className="row gap-sm">
                <input type="radio" name="scope" checked={scope === s} onChange={() => setScope(s)} />
                {s === "all" ? `All (${active.length})` : s === "folder" ? "A folder (incl. subfolders)" : `Pick tests${picked.size ? ` (${picked.size})` : ""}`}
              </label>
            ))}
          </div>
        </Field>
        {scope === "folder" && (
          <select value={folderId ?? ""} onChange={(e) => setFolderId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Choose a folder…</option>
            <FolderOptions folders={folders} />
          </select>
        )}
        {scope === "tests" && (
          <div className="stack-sm">
            <input placeholder="Filter tests" value={filter} onChange={(e) => setFilter(e.target.value)} />
            <div style={{ maxHeight: 280, overflow: "auto", border: "1px solid var(--border)", borderRadius: 6, padding: 4 }}>
              {shown.length === 0 && <div className="muted small" style={{ padding: 8 }}>No tests match.</div>}
              {shown.map((t) => (
                <label key={t.id} className="list-item" style={{ padding: "4px 8px" }}>
                  <input type="checkbox" checked={picked.has(t.id)} onChange={() => toggle(t.id)} />
                  <span className="grow ellipsis">{t.title}</span>
                  {t.has_replay && <span className="small muted">recorded</span>}
                </label>
              ))}
            </div>
          </div>
        )}
        <label className="row gap-sm">
          <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} />
          <span>Re-record with the agent <span className="muted small">(ignore saved replays; slower, uses the LLM)</span></span>
        </label>
        <div>
          <Button variant="primary" onClick={submit} busy={start.busy} disabled={!canStart}>Start run</Button>
        </div>
      </div>
    </Card>
  );
}
