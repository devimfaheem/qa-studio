from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)

# --- Applications ---
class ApplicationIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    base_url: str = Field(min_length=1, max_length=500)
    environment: str = Field("staging", max_length=40)

class ApplicationPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    base_url: str | None = Field(None, min_length=1, max_length=500)
    environment: str | None = Field(None, max_length=40)

class ApplicationOut(ORM):
    id: int
    name: str
    base_url: str
    environment: str
    created_at: datetime | None

# --- Credentials (secret is write-only) ---
class CredentialIn(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    username: str = Field(min_length=1, max_length=200)
    secret: str = Field(min_length=1)

class CredentialPatch(BaseModel):
    label: str | None = Field(None, min_length=1, max_length=80)
    username: str | None = Field(None, min_length=1, max_length=200)
    secret: str | None = Field(None, min_length=1)  # set to rotate

class CredentialOut(ORM):
    id: int
    application_id: int
    label: str
    username: str
    has_secret: bool = True
    created_at: datetime | None

# --- Folders ---
class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    parent_id: int | None = None

class FolderPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    parent_id: int | None = None  # send explicitly (incl. null) to move

class FolderOut(ORM):
    id: int
    name: str
    parent_id: int | None
    created_at: datetime | None

class FolderNode(FolderOut):
    children: list["FolderNode"] = []

# --- Test cases ---
STATUSES = "^(draft|approved|archived)$"
PRIORITIES = "^(low|medium|high|critical)$"

class TestCaseIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    folder_id: int | None = None
    status: str = Field("draft", pattern=STATUSES)
    priority: str = Field("medium", pattern=PRIORITIES)
    tags: list[str] = []
    description: str | None = None
    acceptance_criteria: str | None = None
    steps: list[str] = []
    expected: list[str] = []

class TestCasePatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=255)
    folder_id: int | None = None
    status: str | None = Field(None, pattern=STATUSES)
    priority: str | None = Field(None, pattern=PRIORITIES)
    tags: list[str] | None = None
    description: str | None = None
    acceptance_criteria: str | None = None
    steps: list[str] | None = None
    expected: list[str] | None = None
    change_note: str | None = Field(None, max_length=500)
    base_version: int | None = None  # if set, reject with 409 when the test has moved on

class TestCaseOut(ORM):
    id: int
    folder_id: int | None
    title: str
    status: str
    priority: str
    tags: list[str]
    description: str | None
    acceptance_criteria: str | None
    steps: list[str]
    expected: list[str]
    has_replay: bool
    version: int
    created_at: datetime | None

class TestCaseVersionOut(ORM):
    id: int
    test_case_id: int
    version: int
    snapshot: dict
    change_note: str | None
    created_at: datetime | None

class MoveIn(BaseModel):
    ids: list[int] = Field(min_length=1)
    folder_id: int | None = None

# --- LLM ---
class GenerateIn(BaseModel):
    acceptance_criteria: str = Field(min_length=1)
    application_id: int | None = None
    folder_id: int | None = None  # copied onto drafts so they can be saved as-is

class EdgeCasesIn(GenerateIn):
    existing_titles: list[str] = []

class UpdateIn(BaseModel):
    instruction: str = Field(min_length=1)

class DraftsOut(BaseModel):
    model: str
    drafts: list[TestCaseIn]

class UpdateDraftOut(BaseModel):
    model: str
    test_case_id: int
    base_version: int  # PATCH only if the test is still at this version
    draft: TestCaseIn

class ModelSettings(BaseModel):
    provider: str
    name: str
    base_url: str
    has_key: bool  # the key itself is write-only
    options: dict

class ModelSettingsIn(BaseModel):
    provider: str | None = Field(None, pattern="^(ollama|anthropic|openai|openai_compatible)$")
    base_url: str | None = Field(None, max_length=500, pattern=r"^(https?://.+)?$")
    api_key: str | None = Field(None, max_length=500)
    name: str | None = Field(None, max_length=200)
    options: dict | None = None  # Ollama options, e.g. num_ctx, temperature

class PullIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)

class PromptOut(BaseModel):
    template: str
    is_default: bool

class PromptIn(BaseModel):
    template: str = Field(min_length=1)

# --- Runs ---
class RunIn(BaseModel):
    application_id: int
    credential_id: int | None = None
    test_case_ids: list[int] | None = None  # explicit selection, or
    folder_id: int | None = None  # everything in a folder (incl. subfolders), or
    all: bool = False  # every non-archived test
    force_agent: bool = False  # ignore replay scripts and re-record with the LLM

class RunResultOut(ORM):
    id: int
    test_case_id: int
    test_title: str | None = None
    status: str
    mode: str | None
    duration_ms: int | None
    failure_reason: str | None
    steps_log: list[dict]

class RunOut(ORM):
    id: int
    application_id: int
    credential_id: int | None
    status: str
    created_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    counts: dict[str, int] = {}

class RunDetailOut(RunOut):
    results: list[RunResultOut] = []

class BenchmarkIn(BaseModel):
    name: str | None = None  # defaults to the configured model
