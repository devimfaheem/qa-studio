import { useState } from "react";
import { api } from "../../api";
import { Badge, Button, Card, ErrorBox, Modal, fmtDate, fmtMs } from "../../components/ui";
import { go, useAction, useLoad, usePoll } from "../../hooks";
import type { RunResult, StepLog } from "../../types";
import Progress from "./Progress";

const ACTIVE = new Set(["queued", "running"]);

interface Props {
  runId: number;
  appName: (id: number) => string;
  onChanged: () => void;
  onDeleted: () => void;
}

export default function RunDetail({ runId, appName, onChanged, onDeleted }: Props) {
  const run = useLoad(() => api.runs.get(runId), [runId]);
  const act = useAction();
  const r = run.data;
  const active = !!r && ACTIVE.has(r.status);
  usePoll(run.reload, 2000, active);

  if (!r) return <Card><ErrorBox error={run.error} />{!run.error && <div className="muted">Loading…</div>}</Card>;

  const elapsed = r.started_at ? (r.finished_at ? Date.parse(r.finished_at + "Z") : Date.now()) - Date.parse(r.started_at + "Z") : null;
  const rerun = (ids: number[]) =>
    act.run(async () => {
      const n = await api.runs.create({ application_id: r.application_id, credential_id: r.credential_id, test_case_ids: ids, force_agent: false });
      onChanged();
      go(`/runs/${n.id}`);
    });
  const failedIds = r.results.filter((x) => x.status === "failed" || x.status === "error").map((x) => x.test_case_id);

  return (
    <Card
      title={<span className="row gap-sm">Run #{r.id} <Badge kind={r.status} /></span>}
      actions={
        active ? (
          <Button size="sm" busy={act.busy} onClick={() => act.run(async () => { run.setData(await api.runs.cancel(r.id)); onChanged(); })}>Cancel</Button>
        ) : (
          <>
            {failedIds.length > 0 && <Button size="sm" onClick={() => rerun(failedIds)} busy={act.busy}>Rerun failed</Button>}
            <Button size="sm" onClick={() => rerun(r.results.map((x) => x.test_case_id))} busy={act.busy}>Rerun all</Button>
            {/* only rendered once the run is finished; the API returns 409 for active runs */}
            <a className="btn btn-default btn-sm" href={api.runs.exportUrl(r.id)} download>Export to Excel</a>
            <Button size="sm" variant="danger" onClick={() => confirm(`Delete run #${r.id} and its screenshots?`) && act.run(async () => { await api.runs.remove(r.id); onDeleted(); })}>
              Delete
            </Button>
          </>
        )
      }
    >
      <ErrorBox error={act.error || run.error} />
      <div className="grid-3" style={{ marginBottom: 12 }}>
        <div><div className="field-label">Application</div>{appName(r.application_id)}</div>
        <div><div className="field-label">Started</div>{fmtDate(r.started_at ?? r.created_at)}</div>
        <div><div className="field-label">Duration</div>{fmtMs(elapsed)}{active && " (running)"}</div>
      </div>
      <div className="counts" style={{ marginBottom: 6 }}>
        {Object.entries(r.counts).map(([k, v]) => <Badge key={k} kind={k}>{`${v} ${k}`}</Badge>)}
      </div>
      <Progress counts={r.counts} />
      {r.status === "running" && <p className="muted small">Agent steps on a CPU model take ~20 s each. This page updates by itself.</p>}
      <div style={{ marginTop: 14 }}>
        {r.results.map((res) => <ResultRow key={res.id} res={res} defaultOpen={res.status === "running" || (r.results.length === 1 && !active)} />)}
      </div>
    </Card>
  );
}

function ResultRow({ res, defaultOpen }: { res: RunResult; defaultOpen: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const [shot, setShot] = useState<StepLog | null>(null);
  return (
    <div className="result">
      <div className="result-head" onClick={() => setOpen(!open)}>
        <span className="tree-toggle">{open ? "▼" : "▶"}</span>
        <Badge kind={res.status} />
        <span className="grow ellipsis" title={res.test_title ?? ""}>{res.test_title ?? `Deleted test #${res.test_case_id}`}</span>
        {res.mode && <Badge kind={res.mode} />}
        <span className="small muted">{res.steps_log.length} steps · {fmtMs(res.duration_ms)}</span>
      </div>
      {open && (
        <div className="result-body">
          {res.failure_reason && <div className="failure">{res.failure_reason}</div>}
          {res.steps_log.length === 0 ? (
            <div className="muted small">{res.status === "queued" ? "Waiting for its turn." : res.status === "running" ? "Starting the browser…" : "No steps recorded."}</div>
          ) : (
            <div className="steps">
              {res.steps_log.map((s) => (
                <div key={s.n} className={`step ${s.error ? "step-error" : ""}`}>
                  {s.screenshot ? (
                    <img src={s.screenshot} alt={`Step ${s.n}`} loading="lazy" onClick={() => setShot(s)} />
                  ) : (
                    <div className="step-noimg">no screenshot</div>
                  )}
                  <div className="step-info">
                    <div className="row gap-sm"><strong>{s.n}</strong><Badge kind={s.mode} /></div>
                    {s.goal && <div>{s.goal}</div>}
                    {s.actions.length > 0 && <div className="step-actions">{s.actions.map(fmtAction).join(" → ")}</div>}
                    {s.results.map((x, i) => <div key={i} className="muted">{x}</div>)}
                    {s.error && <div className="step-err">{s.error}</div>}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
      {shot && (
        <Modal title={`Step ${shot.n}${shot.url ? ` · ${shot.url}` : ""}`} onClose={() => setShot(null)} wide>
          <div className="lightbox"><img src={shot.screenshot!} alt={`Step ${shot.n}`} /></div>
        </Modal>
      )}
    </div>
  );
}

/** {input: {index: 3, text: "x"}} -> input(index=3, text="x") */
function fmtAction(a: Record<string, unknown>): string {
  return Object.entries(a)
    .map(([name, params]) => {
      if (!params || typeof params !== "object") return name;
      const args = Object.entries(params as Record<string, unknown>)
        .filter(([k]) => !["new_tab", "clear", "files_to_display"].includes(k))
        .map(([k, v]) => `${k}=${typeof v === "string" ? JSON.stringify(v.length > 60 ? v.slice(0, 60) + "…" : v) : JSON.stringify(v)}`);
      return `${name}(${args.join(", ")})`;
    })
    .join(", ");
}
