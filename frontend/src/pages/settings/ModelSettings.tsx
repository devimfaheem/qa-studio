import { useEffect, useState } from "react";
import { api } from "../../api";
import { Button, Card, ErrorBox, Field } from "../../components/ui";
import { useAction } from "../../hooks";
import type { ModelSettings as Saved, OllamaModel, Provider, ProviderId } from "../../types";

// Offered before the provider's own list is available (that needs a saved key).
const SUGGESTED: Partial<Record<ProviderId, string[]>> = {
  anthropic: ["claude-opus-5-6", "claude-opus-5-5", "claude-sonnet-5-6", "claude-haiku-5-5"],
};

interface Props {
  saved: Saved;
  providers: Provider[];
  models: OllamaModel[];
  onSaved: (s: Saved) => void;
}

export default function ModelSettings({ saved, providers, models, onSaved }: Props) {
  const [provider, setProvider] = useState<ProviderId>(saved.provider);
  const [name, setName] = useState("");
  const [key, setKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [ctx, setCtx] = useState("8192");
  const [temp, setTemp] = useState("0.2");
  const [extra, setExtra] = useState("{}");
  const [note, setNote] = useState("");
  const save = useAction();
  const test = useAction();

  useEffect(() => {
    const { num_ctx, temperature, ...rest } = saved.options as Record<string, unknown>;
    setProvider(saved.provider);
    setName(saved.name);
    setBaseUrl(saved.base_url);
    setCtx(String(num_ctx ?? 8192));
    setTemp(String(temperature ?? 0.2));
    setExtra(JSON.stringify(rest, null, 2));
  }, [saved]);

  const info = providers.find((p) => p.id === provider);
  const local = provider === "ollama";
  const switching = provider !== saved.provider;
  const hasKey = !switching && saved.has_key;
  const options = [...new Set([...(switching ? [] : models.map((m) => m.name)), ...(SUGGESTED[provider] ?? [])])];
  const notInstalled = local && !switching && !!name && models.length > 0 && !models.some((m) => m.name === name);

  const pickProvider = (id: ProviderId) => {
    setProvider(id);
    setKey("");
    setNote("");
    setName(id === saved.provider ? saved.name : providers.find((p) => p.id === id)?.default_model ?? "");
  };

  const submit = () =>
    save.run(async () => {
      let opts: Record<string, unknown> | undefined;
      if (local) {
        try {
          opts = { ...JSON.parse(extra || "{}"), num_ctx: Number(ctx), temperature: Number(temp) };
        } catch {
          throw new Error('Other options must be valid JSON, e.g. {"top_p": 0.9}');
        }
      }
      onSaved(await api.llm.saveSettings({
        provider,
        name: name.trim(),
        options: opts,
        base_url: provider === "openai_compatible" ? baseUrl.trim() : undefined,
        api_key: key.trim() || undefined,
      }));
      setKey("");
      setNote("Saved");
    });

  return (
    <Card title="Model">
      <form className="stack" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <ErrorBox error={save.error || test.error} />
        <div className="grid-2">
          <Field label="Provider">
            <select value={provider} onChange={(e) => pickProvider(e.target.value as ProviderId)}>
              {providers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
            </select>
          </Field>
          <Field label="Model" hint={notInstalled ? "Not installed yet. Pull it below." : local ? undefined : "Pick from the list or type any model ID."}>
            <input list="model-options" value={name} onChange={(e) => setName(e.target.value)} required />
            <datalist id="model-options">{options.map((m) => <option key={m} value={m} />)}</datalist>
          </Field>
        </div>
        {provider === "openai_compatible" && (
          <Field label="Server address (base URL)" hint="Changing it removes the saved key, so enter the key again.">
            <input type="url" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="https://openrouter.ai/api/v1" required />
          </Field>
        )}
        {info?.needs_key && (
          <>
            <Field label="API key" hint="Stored encrypted and never shown again.">
              <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)}
                placeholder={hasKey ? "Saved. Type to replace it." : "Paste your API key"} required={!hasKey} />
            </Field>
            <div className="alert alert-info" style={{ marginBottom: 0 }}>
              With a hosted model, your acceptance criteria and the text of the tested pages are sent to that provider and billed to your key. Stored passwords are not.
            </div>
          </>
        )}
        {local && (
          <>
            <div className="grid-2">
              <Field label="Context window (num_ctx)" hint="~8k keeps one small model fast in memory.">
                <input type="number" min={2048} step={1024} value={ctx} onChange={(e) => setCtx(e.target.value)} />
              </Field>
              <Field label="Temperature">
                <input type="number" min={0} max={2} step={0.05} value={temp} onChange={(e) => setTemp(e.target.value)} />
              </Field>
            </div>
            <Field label="Other Ollama options (JSON)">
              <textarea rows={3} className="mono" value={extra} onChange={(e) => setExtra(e.target.value)} />
            </Field>
          </>
        )}
        <div className="row gap-sm wrap">
          <Button type="submit" variant="primary" busy={save.busy}>Save</Button>
          <Button type="button" busy={test.busy} disabled={switching}
            onClick={() => { setNote(""); test.run(async () => { await api.llm.test(); setNote("Connection works"); }); }}>
            Test saved connection
          </Button>
          {note && <span className="small muted">{note}</span>}
          {info?.needs_key && hasKey && (
            <Button type="button" variant="ghost" className="right"
              onClick={() => save.run(async () => { onSaved(await api.llm.deleteKey()); setNote("Key removed"); })}>
              Remove saved key
            </Button>
          )}
        </div>
      </form>
    </Card>
  );
}
