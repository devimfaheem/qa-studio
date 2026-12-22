import { useState } from "react";
import { api } from "../../api";
import { Button, Card, ErrorBox, Field, fmtBytes, fmtDate } from "../../components/ui";
import { useAction, useLoad } from "../../hooks";
import type { ModelSettings, OllamaModel } from "../../types";

const SUGGESTED = ["qwen2.5:3b", "qwen2.5:7b", "llama3.2:3b"];

interface Props {
  models: ReturnType<typeof useLoad<OllamaModel[]>>;
  saved: ModelSettings;
  onSaved: (s: ModelSettings) => void;
}

export default function OllamaModels({ models, saved, onSaved }: Props) {
  const [pullName, setPullName] = useState("");
  const pull = useAction();
  const select = useAction();
  const installed = models.data ?? [];

  return (
    <Card title="Installed models" actions={<Button size="sm" variant="ghost" onClick={models.reload}>Refresh</Button>}>
      <ErrorBox error={(models.error && `Can't reach Ollama: ${models.error}`) || select.error} />
      {installed.length > 0 && (
        <div className="table-wrap"><table>
          <thead><tr><th>Name</th><th>Size</th><th>Modified</th><th /></tr></thead>
          <tbody>
            {installed.map((m) => (
              <tr key={m.name}>
                <td className="mono">{m.name}{m.name === saved.name && <span className="badge badge-ok" style={{ marginLeft: 6 }}>in use</span>}</td>
                <td>{fmtBytes(m.size)}</td>
                <td className="muted">{fmtDate(m.modified_at)}</td>
                <td style={{ textAlign: "right" }}>
                  {m.name !== saved.name && (
                    <Button size="sm" onClick={() => select.run(async () => onSaved(await api.llm.saveSettings({ name: m.name })))}>Use</Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      <form
        className="row gap-sm wrap"
        style={{ marginTop: 12, alignItems: "flex-end" }}
        onSubmit={(e) => {
          e.preventDefault();
          pull.run(async () => {
            await api.llm.pull(pullName.trim());
            setPullName("");
            await models.reload();
          });
        }}
      >
        <Field label="Pull a model">
          <input value={pullName} onChange={(e) => setPullName(e.target.value)} placeholder="qwen2.5:7b" list="suggested-models" style={{ width: 220 }} />
          <datalist id="suggested-models">{SUGGESTED.map((s) => <option key={s} value={s} />)}</datalist>
        </Field>
        <Button type="submit" busy={pull.busy} disabled={!pullName.trim()}>Pull</Button>
        {pull.busy && <span className="small muted">Downloading. Multi-GB models take a few minutes; keep this page open.</span>}
      </form>
      <ErrorBox error={pull.error} />
    </Card>
  );
}
