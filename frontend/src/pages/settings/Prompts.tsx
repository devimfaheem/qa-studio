import { useEffect, useState } from "react";
import { api } from "../../api";
import { Badge, Button, Card, ErrorBox } from "../../components/ui";
import { useAction, useLoad } from "../../hooks";

const LABELS: Record<string, string> = {
  system: "System",
  generate: "Generate tests",
  edge_cases: "Edge cases",
  update: "Update test",
};

export default function Prompts() {
  const prompts = useLoad(() => api.llm.prompts(), []);
  const names = Object.keys(prompts.data ?? {});
  const [tab, setTab] = useState<string | null>(null);
  const [text, setText] = useState("");
  const act = useAction();
  const current = tab ?? names[0];
  const p = current ? prompts.data?.[current] : undefined;

  useEffect(() => {
    if (p) setText(p.template);
  }, [current, p?.template]); // eslint-disable-line react-hooks/exhaustive-deps

  const store = (fn: () => Promise<{ template: string; is_default: boolean }>) =>
    act.run(async () => {
      const updated = await fn();
      prompts.setData({ ...prompts.data!, [current!]: updated });
    });

  return (
    <Card title="Prompt templates">
      <ErrorBox error={prompts.error || act.error} />
      <div className="tabs">
        {names.map((n) => (
          <button key={n} className={`tab ${n === current ? "active" : ""}`} onClick={() => setTab(n)}>
            {LABELS[n] ?? n}
            {!prompts.data![n].is_default && <span className="muted"> •</span>}
          </button>
        ))}
      </div>
      {p && (
        <div className="stack">
          <div className="row gap-sm small muted">
            <Badge kind={p.is_default ? "info" : "warn"}>{p.is_default ? "default" : "customised"}</Badge>
            <span>Placeholders like <code>$acceptance_criteria</code> are filled in at request time; keep them.</span>
          </div>
          <textarea className="prompt-editor" value={text} onChange={(e) => setText(e.target.value)} spellCheck={false} />
          <div className="row gap-sm">
            <Button variant="primary" busy={act.busy} disabled={text === p.template || !text.trim()} onClick={() => store(() => api.llm.savePrompt(current!, text))}>
              Save
            </Button>
            {text !== p.template && <Button variant="ghost" onClick={() => setText(p.template)}>Discard</Button>}
            {!p.is_default && (
              <Button className="right" variant="danger" onClick={() => confirm("Reset this prompt to the built-in default?") && store(() => api.llm.resetPrompt(current!))}>
                Reset to default
              </Button>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
