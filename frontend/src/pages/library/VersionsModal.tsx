import { useState } from "react";
import { api } from "../../api";
import { Button, ErrorBox, Modal, fmtDate } from "../../components/ui";
import { useAction, useLoad } from "../../hooks";
import type { TestCase } from "../../types";
import DraftView from "./DraftView";
import { toInput } from "./TestEditor";

export default function VersionsModal({ test, onClose, onRestored }: { test: TestCase; onClose: () => void; onRestored: (t: TestCase) => void }) {
  const versions = useLoad(() => api.tests.versions(test.id), [test.id]);
  const [picked, setPicked] = useState<number | null>(null);
  const restore = useAction();
  const v = versions.data?.find((x) => x.version === picked) ?? versions.data?.[0];

  return (
    <Modal title={`History: ${test.title}`} onClose={onClose} wide>
      <ErrorBox error={versions.error || restore.error} />
      <div className="split split-2">
        <div className="list">
          {versions.data?.map((x) => (
            <div key={x.id} className={`list-item ${x.version === v?.version ? "selected" : ""}`} onClick={() => setPicked(x.version)}>
              <div className="grow">
                <div className="list-item-title">v{x.version}{x.version === test.version && <span className="muted"> · current</span>}</div>
                <div className="small muted ellipsis">{x.change_note || "—"}</div>
                <div className="small muted">{fmtDate(x.created_at)}</div>
              </div>
            </div>
          ))}
        </div>
        {v && (
          <div className="stack">
            <div className="diff-col">
              <DraftView draft={v.snapshot} compare={v.version === test.version ? undefined : toInput(test)} />
            </div>
            {v.version !== test.version && (
              <div className="row gap-sm">
                <Button variant="primary" busy={restore.busy} onClick={() => restore.run(async () => onRestored(await api.tests.restore(test.id, v.version)))}>
                  Restore v{v.version}
                </Button>
                <span className="muted small">Saves it as a new version; highlighted parts differ from the current one.</span>
              </div>
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}
