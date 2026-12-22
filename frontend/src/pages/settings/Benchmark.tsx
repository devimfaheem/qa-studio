import { useState } from "react";
import { api, errMsg } from "../../api";
import { Badge, Button, Card, Empty, fmtMs } from "../../components/ui";
import type { Benchmark as Result, OllamaModel } from "../../types";

type Row = { model: string; result?: Result; error?: string; running?: boolean };

export default function Benchmark({ models }: { models: OllamaModel[] }) {
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [rows, setRows] = useState<Row[]>([]);
  const [busy, setBusy] = useState(false);

  const toggle = (n: string) =>
    setPicked((s) => {
      const x = new Set(s);
      if (x.has(n)) x.delete(n);
      else x.add(n);
      return x;
    });

  const run = async () => {
    const names = models.map((m) => m.name).filter((n) => picked.has(n));
    setBusy(true);
    setRows(names.map((model) => ({ model })));
    for (const model of names) {  // one at a time: Ollama keeps one model loaded
      setRows((r) => r.map((x) => (x.model === model ? { ...x, running: true } : x)));
      try {
        const result = await api.llm.benchmark(model);
        setRows((r) => r.map((x) => (x.model === model ? { model, result } : x)));
      } catch (e) {
        setRows((r) => r.map((x) => (x.model === model ? { model, error: errMsg(e) } : x)));
      }
    }
    setBusy(false);
  };

  return (
    <Card title="Benchmark">
      <p className="muted small" style={{ marginTop: 0 }}>
        Sends the same short structured-output request to each model with your saved options. The first call includes
        loading the model into memory.
      </p>
      {models.length === 0 ? (
        <Empty title="No models installed" />
      ) : (
        <div className="row gap wrap" style={{ marginBottom: 12 }}>
          {models.map((m) => (
            <label key={m.name} className="row gap-sm">
              <input type="checkbox" checked={picked.has(m.name)} onChange={() => toggle(m.name)} />
              <span className="mono">{m.name}</span>
            </label>
          ))}
          <Button onClick={run} busy={busy} disabled={!picked.size}>Run benchmark</Button>
        </div>
      )}
      {rows.length > 0 && (
        <div className="table-wrap"><table>
          <thead>
            <tr><th>Model</th><th>Total</th><th>Load</th><th>Prompt</th><th>Output</th><th>Valid JSON</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.model}>
                <td className="mono">{r.model}</td>
                {r.result ? (
                  <>
                    <td>{fmtMs(r.result.total_ms)}</td>
                    <td>{fmtMs(r.result.load_ms)}</td>
                    <td>{r.result.prompt_tps ?? "—"} tok/s</td>
                    <td><strong>{r.result.output_tps ?? "—"} tok/s</strong> <span className="muted small">({r.result.output_tokens} tok)</span></td>
                    <td><Badge kind={r.result.json_ok ? "ok" : "failed"}>{r.result.json_ok ? "yes" : "no"}</Badge></td>
                  </>
                ) : (
                  <td colSpan={5} className={r.error ? "step-err" : "muted"}>{r.error ?? (r.running ? "Running…" : "Waiting")}</td>
                )}
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </Card>
  );
}
