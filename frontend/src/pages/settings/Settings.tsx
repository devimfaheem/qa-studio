import { api } from "../../api";
import { ErrorBox } from "../../components/ui";
import { useLoad } from "../../hooks";
import Benchmark from "./Benchmark";
import ModelSettings from "./ModelSettings";
import OllamaModels from "./OllamaModels";
import Prompts from "./Prompts";

export default function Settings() {
  const settings = useLoad(() => api.llm.settings(), []);
  const providers = useLoad(() => api.llm.providers(), []);
  const saved = settings.data;
  // hosted providers can only list models once a key is stored
  const models = useLoad(
    () => (saved && (saved.provider === "ollama" || saved.has_key) ? api.llm.models() : Promise.resolve([])),
    [saved?.provider, saved?.has_key, saved?.base_url],
  );
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Settings</h1>
          <div className="page-sub">One model writes the tests and drives the browser: a local one, or your own API key.</div>
        </div>
      </div>
      <ErrorBox error={settings.error || providers.error || (saved?.provider !== "ollama" ? models.error : null)} />
      {saved && providers.data && (
        <ModelSettings saved={saved} providers={providers.data} models={models.data ?? []} onSaved={settings.setData} />
      )}
      {saved?.provider === "ollama" && (
        <>
          <OllamaModels models={models} saved={saved} onSaved={settings.setData} />
          <Benchmark models={models.data ?? []} />
        </>
      )}
      <Prompts />
    </>
  );
}
