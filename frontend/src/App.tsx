import { api } from "./api";
import { useHashRoute, useLoad, usePoll } from "./hooks";
import Applications from "./pages/Applications";
import Library from "./pages/library/Library";
import Runs from "./pages/runs/Runs";
import Settings from "./pages/settings/Settings";

// 24x24 filled icon paths
const NAV = [
  { key: "apps", label: "Applications", icon: "M3 3h8v8H3zM13 3h8v8h-8zM3 13h8v8H3zM13 13h8v8h-8z" },
  { key: "library", label: "Test Library", icon: "M5 2h14a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zm2 5v2h10V7zm0 4v2h10v-2zm0 4v2h7v-2z" },
  { key: "runs", label: "Runs", icon: "M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zm-2 6v8l6-4z" },
  { key: "settings", label: "Settings", icon: "M3 5h10v2H3zm14-2h2v6h-2v-2h-2V5h2zM11 11h10v2H11zM5 9h2v6H5v-2H3v-2h2zM3 17h12v2H3zm16-2h2v6h-2v-2h-2v-2h2z" },
];

export default function App() {
  const route = useHashRoute();
  const page = route.parts[0] ?? "library";
  const health = useLoad(() => api.health(), []);
  const model = useLoad(() => api.llm.settings(), [page]);
  usePoll(health.reload, 15000, true);

  const apiOk = !health.error && health.data?.ok;
  const ollamaOk = apiOk && health.data?.ollama;

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">QA</span> <span className="brand-name">Studio</span>
        </div>
        <nav>
          {NAV.map((n) => (
            <a key={n.key} href={`#/${n.key}`} className={`nav-item ${page === n.key ? "active" : ""}`} title={n.label}>
              <svg className="nav-icon" viewBox="0 0 24 24" aria-hidden><path d={n.icon} /></svg>
              <span className="nav-label">{n.label}</span>
            </a>
          ))}
        </nav>
      </aside>
      <div className="content">
        <header className="topbar">
          <div className="brand"><span className="brand-mark">QA</span> <span className="brand-name">Studio</span></div>
          <div className="topbar-status">
            <div className="status-line" title="Backend API">
              <span className={`dot ${apiOk ? "ok" : "bad"}`} /> API
            </div>
            {model.data?.provider === "ollama" ? (
              <div className="status-line" title="Ollama server">
                <span className={`dot ${ollamaOk ? "ok" : "bad"}`} /> Ollama
              </div>
            ) : (
              model.data && (
                <div className="status-line" title="Hosted model provider">
                  <span className={`dot ${model.data.has_key ? "ok" : "bad"}`} /> {model.data.has_key ? "API key saved" : "No API key"}
                </div>
              )
            )}
            {model.data && (
              <div className="status-line status-model muted" title="Model used for authoring and runs">
                {model.data.name}
              </div>
            )}
          </div>
        </header>
        <main className="main">
        <div className="page">
          {page === "apps" && <Applications />}
          {page === "library" && <Library />}
          {page === "runs" && <Runs parts={route.parts.slice(1)} query={route.query} />}
          {page === "settings" && <Settings />}
          {!NAV.some((n) => n.key === page) && <Library />}
        </div>
        </main>
      </div>
    </div>
  );
}
