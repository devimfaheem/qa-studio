// Mirrors backend/app/schemas.py
export interface Application {
  id: number;
  name: string;
  base_url: string;
  environment: string;
  created_at: string | null;
}

export interface Credential {
  id: number;
  application_id: number;
  label: string;
  username: string;
  has_secret: boolean;
  created_at: string | null;
}

export interface Folder {
  id: number;
  name: string;
  parent_id: number | null;
  created_at: string | null;
}

export interface FolderNode extends Folder {
  children: FolderNode[];
}

export type Status = "draft" | "approved" | "archived";
export type Priority = "low" | "medium" | "high" | "critical";

export interface TestCaseIn {
  title: string;
  folder_id: number | null;
  status: Status;
  priority: Priority;
  tags: string[];
  description: string | null;
  acceptance_criteria: string | null;
  steps: string[];
  expected: string[];
}

export interface TestCase extends TestCaseIn {
  id: number;
  has_replay: boolean;
  version: number;
  created_at: string | null;
}

export interface TestCaseVersion {
  id: number;
  test_case_id: number;
  version: number;
  snapshot: Partial<TestCaseIn>;
  change_note: string | null;
  created_at: string | null;
}

export interface DraftsOut {
  model: string;
  drafts: TestCaseIn[];
}

export interface UpdateDraftOut {
  model: string;
  test_case_id: number;
  base_version: number;
  draft: TestCaseIn;
}

export type ProviderId = "ollama" | "anthropic" | "openai" | "openai_compatible";

export interface Provider {
  id: ProviderId;
  label: string;
  needs_key: boolean;
  default_model: string;
}

export interface ModelSettings {
  provider: ProviderId;
  base_url: string;
  has_key: boolean;
  name: string;
  options: Record<string, unknown>;
}

export interface OllamaModel {
  name: string;
  size: number | null;
  modified_at: string | null;
}

export interface Prompt {
  template: string;
  is_default: boolean;
}

export interface Benchmark {
  model: string;
  total_ms: number;
  load_ms: number;
  prompt_tokens: number | null;
  prompt_tps: number | null;
  output_tokens: number | null;
  output_tps: number | null;
  json_ok: boolean;
}

export type RunStatus = "queued" | "running" | "passed" | "failed" | "cancelled" | "error";
export type ResultStatus = "queued" | "running" | "passed" | "failed" | "error" | "skipped";

export interface Run {
  id: number;
  application_id: number;
  credential_id: number | null;
  status: RunStatus;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  counts: Partial<Record<ResultStatus, number>>;
}

export interface StepLog {
  n: number;
  mode: "agent" | "replay" | "heal" | "direct";
  url: string | null;
  screenshot: string | null;
  goal: string | null;
  actions: Record<string, unknown>[];
  results: string[];
  error: string | null;
}

export interface RunResult {
  id: number;
  test_case_id: number;
  test_title: string | null;
  status: ResultStatus;
  mode: "replay" | "agent" | "healed" | "direct" | null;
  duration_ms: number | null;
  failure_reason: string | null;
  steps_log: StepLog[];
}

export interface RunDetail extends Run {
  results: RunResult[];
}

export interface RunIn {
  application_id: number;
  credential_id: number | null;
  test_case_ids?: number[];
  folder_id?: number;
  all?: boolean;
  force_agent: boolean;
}
