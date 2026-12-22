import type {
  Application, Benchmark, Credential, DraftsOut, Folder, FolderNode, ModelSettings, Provider, ProviderId, OllamaModel,
  Prompt, Run, RunDetail, RunIn, TestCase, TestCaseIn, TestCaseVersion, UpdateDraftOut,
} from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") msg = data.detail;
      else if (Array.isArray(data.detail)) msg = data.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const get = <T>(p: string) => req<T>("GET", p);
const post = <T>(p: string, b?: unknown) => req<T>("POST", p, b ?? {});
const patch = <T>(p: string, b: unknown) => req<T>("PATCH", p, b);
const put = <T>(p: string, b: unknown) => req<T>("PUT", p, b);
const del = <T = void>(p: string) => req<T>("DELETE", p);

function qs(params: Record<string, string | number | boolean | undefined | null>) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
}

export const api = {
  health: () => get<{ ok: boolean; ollama: boolean }>("/health"),

  apps: {
    list: () => get<Application[]>("/api/applications"),
    create: (b: Omit<Application, "id" | "created_at">) => post<Application>("/api/applications", b),
    update: (id: number, b: Partial<Application>) => patch<Application>(`/api/applications/${id}`, b),
    remove: (id: number) => del(`/api/applications/${id}`),
    credentials: (id: number) => get<Credential[]>(`/api/applications/${id}/credentials`),
    addCredential: (id: number, b: { label: string; username: string; secret: string }) =>
      post<Credential>(`/api/applications/${id}/credentials`, b),
  },

  credentials: {
    update: (id: number, b: { label?: string; username?: string; secret?: string }) =>
      patch<Credential>(`/api/credentials/${id}`, b),
    remove: (id: number) => del(`/api/credentials/${id}`),
  },

  folders: {
    tree: () => get<FolderNode[]>("/api/folders/tree"),
    create: (name: string, parent_id: number | null) => post<Folder>("/api/folders", { name, parent_id }),
    update: (id: number, b: { name?: string; parent_id?: number | null }) => patch<Folder>(`/api/folders/${id}`, b),
    remove: (id: number) => del(`/api/folders/${id}`),
  },

  tests: {
    list: (f: { folder_id?: number; unfiled?: boolean; status?: string; tag?: string; q?: string }) =>
      get<TestCase[]>(`/api/test-cases${qs(f)}`),
    get: (id: number) => get<TestCase>(`/api/test-cases/${id}`),
    create: (b: TestCaseIn) => post<TestCase>("/api/test-cases", b),
    update: (id: number, b: Partial<TestCaseIn> & { change_note?: string; base_version?: number }) =>
      patch<TestCase>(`/api/test-cases/${id}`, b),
    remove: (id: number) => del(`/api/test-cases/${id}`),
    move: (ids: number[], folder_id: number | null) => post<TestCase[]>("/api/test-cases/move", { ids, folder_id }),
    versions: (id: number) => get<TestCaseVersion[]>(`/api/test-cases/${id}/versions`),
    restore: (id: number, v: number) => post<TestCase>(`/api/test-cases/${id}/versions/${v}/restore`),
    clearReplay: (id: number) => del<TestCase>(`/api/test-cases/${id}/replay`),
  },

  llm: {
    settings: () => get<ModelSettings>("/api/llm/settings"),
    saveSettings: (b: { provider?: ProviderId; name?: string; options?: Record<string, unknown>; base_url?: string; api_key?: string }) =>
      put<ModelSettings>("/api/llm/settings", b),
    deleteKey: () => del<ModelSettings>("/api/llm/settings/key"),
    providers: () => get<Provider[]>("/api/llm/providers"),
    test: () => post<{ ok: boolean }>("/api/llm/test"),
    models: () => get<OllamaModel[]>("/api/llm/models"),
    pull: (name: string) => post<unknown>("/api/llm/models/pull", { name }),
    benchmark: (name?: string) => post<Benchmark>("/api/llm/benchmark", { name }),
    prompts: () => get<Record<string, Prompt>>("/api/llm/prompts"),
    savePrompt: (name: string, template: string) => put<Prompt>(`/api/llm/prompts/${name}`, { template }),
    resetPrompt: (name: string) => del<Prompt>(`/api/llm/prompts/${name}`),
    generate: (b: { acceptance_criteria: string; application_id?: number | null; folder_id?: number | null }) =>
      post<DraftsOut>("/api/llm/generate", b),
    edgeCases: (b: { acceptance_criteria: string; application_id?: number | null; folder_id?: number | null; existing_titles: string[] }) =>
      post<DraftsOut>("/api/llm/edge-cases", b),
    updateTest: (id: number, instruction: string) =>
      post<UpdateDraftOut>(`/api/llm/test-cases/${id}/update`, { instruction }),
  },

  runs: {
    list: (application_id?: number) => get<Run[]>(`/api/runs${qs({ application_id })}`),
    get: (id: number) => get<RunDetail>(`/api/runs/${id}`),
    create: (b: RunIn) => post<RunDetail>("/api/runs", b),
    cancel: (id: number) => post<RunDetail>(`/api/runs/${id}/cancel`),
    remove: (id: number) => del(`/api/runs/${id}`),
    exportUrl: (id: number) => `/api/runs/${id}/export.xlsx`,
  },
};

export const errMsg = (e: unknown) => (e instanceof Error ? e.message : String(e));
