import { api } from "../../api";
import { Badge, Button, Card, Empty, ErrorBox, fmtDate } from "../../components/ui";
import { go, useLoad, usePoll, useRevealOnPhone } from "../../hooks";
import NewRun from "./NewRun";
import Progress from "./Progress";
import RunDetail from "./RunDetail";

export const ACTIVE = new Set(["queued", "running"]);

export default function Runs({ parts, query }: { parts: string[]; query: URLSearchParams }) {
  const runs = useLoad(() => api.runs.list(), []);
  const apps = useLoad(() => api.apps.list(), []);
  const appName = (id: number) => apps.data?.find((a) => a.id === id)?.name ?? `App ${id}`;
  usePoll(runs.reload, 3000, !!runs.data?.some((r) => ACTIVE.has(r.status)));

  const view = parts[0] ?? (runs.data?.length ? String(runs.data[0].id) : "new");
  const runId = Number(view);
  const detail = useRevealOnPhone(parts[0] ?? null);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Runs</h1>
          <div className="page-sub">Recorded tests replay without the LLM; the rest are run by the browser agent, one test at a time.</div>
        </div>
        <Button variant="primary" onClick={() => go("/runs/new")}>New run</Button>
      </div>
      <ErrorBox error={runs.error} />
      <div className="split split-2">
        <Card className="flush" title="History">
          <div className="list card-list scroll-list">
            {runs.data?.length === 0 && <Empty title="No runs yet">Start one to see results here.</Empty>}
            {runs.data?.map((r) => {
              const total = Object.values(r.counts).reduce((a, b) => a + (b ?? 0), 0);
              return (
                <a key={r.id} href={`#/runs/${r.id}`} className={`list-item ${r.id === runId ? "selected" : ""}`} style={{ color: "inherit", textDecoration: "none", display: "block" }}>
                  <div className="row gap-sm">
                    <span className="list-item-title grow">#{r.id} · {appName(r.application_id)}</span>
                    <Badge kind={r.status} />
                  </div>
                  <div className="small muted" style={{ margin: "2px 0 6px" }}>
                    {fmtDate(r.created_at)} · {total} test{total === 1 ? "" : "s"}
                  </div>
                  <Progress counts={r.counts} />
                </a>
              );
            })}
          </div>
        </Card>
        <div ref={detail}>
          {view === "new" ? (
            <NewRun
              preselected={query.get("tests")?.split(",").map(Number).filter(Boolean) ?? []}
              onStarted={(id) => {
                runs.reload();
                go(`/runs/${id}`);
              }}
            />
          ) : Number.isFinite(runId) ? (
            <RunDetail
              key={runId}
              runId={runId}
              appName={appName}
              onChanged={runs.reload}
              onDeleted={() => {
                runs.reload();
                go("/runs");
              }}
            />
          ) : null}
        </div>
      </div>
    </>
  );
}
