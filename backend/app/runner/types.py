"""Data passed between the run worker and an execution engine (browser-use, or a fake in tests)."""
from dataclasses import dataclass, field
from typing import Awaitable, Callable


@dataclass
class TestSpec:
    id: int
    title: str
    steps: list[str]
    expected: list[str]
    replay_script: dict | None  # serialized AgentHistoryList from the last pass


@dataclass
class RunContext:
    run_id: int
    base_url: str
    username: str | None
    password: str | None  # decrypted only in memory; never logged, stored or sent to the LLM
    model: str
    ollama_url: str
    ollama_options: dict
    screenshot_dir: str  # absolute dir for this run
    screenshot_url: str  # URL prefix the API serves that dir under
    force_agent: bool = False
    provider: str = "ollama"
    api_key: str | None = field(default=None, repr=False)
    base_llm_url: str = ""  # only for OpenAI-compatible servers
    should_stop: Callable[[], Awaitable[bool]] = field(default=None)  # type: ignore[assignment]


@dataclass
class Outcome:
    status: str  # passed|failed|error
    mode: str  # replay|agent|healed
    failure_reason: str | None = None
    steps: list[dict] = field(default_factory=list)  # {n, mode, goal, actions, error, url, screenshot}
    replay_script: dict | None = None  # new script to store (None = keep the old one)
    clear_replay: bool = False  # drop the stored script (it no longer works)
