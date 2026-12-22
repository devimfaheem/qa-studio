from datetime import datetime
from sqlalchemy import String, Text, JSON, ForeignKey, DateTime, Integer, func
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base

class TS:
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

class Application(TS, Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    base_url: Mapped[str] = mapped_column(String(500))
    environment: Mapped[str] = mapped_column(String(40), default="staging")

class Credential(TS, Base):
    __tablename__ = "credentials"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(80))          # e.g. "admin"
    username: Mapped[str] = mapped_column(String(200))
    secret_enc: Mapped[str] = mapped_column(Text)            # Fernet-encrypted

class Folder(TS, Base):
    __tablename__ = "folders"
    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("folders.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))

class TestCase(TS, Base):
    __tablename__ = "test_cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    folder_id: Mapped[int | None] = mapped_column(ForeignKey("folders.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|approved|archived
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    description: Mapped[str | None] = mapped_column(Text)
    acceptance_criteria: Mapped[str | None] = mapped_column(Text)
    steps: Mapped[list] = mapped_column(JSON, default=list)
    expected: Mapped[list] = mapped_column(JSON, default=list)
    replay_script: Mapped[list | None] = mapped_column(JSON)   # recorded actions after a pass
    version: Mapped[int] = mapped_column(Integer, default=1)

    @property
    def has_replay(self) -> bool:
        return bool(self.replay_script)

class TestCaseVersion(TS, Base):
    __tablename__ = "test_case_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    test_case_id: Mapped[int] = mapped_column(ForeignKey("test_cases.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)
    change_note: Mapped[str | None] = mapped_column(String(500))

class Run(TS, Base):
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"))
    credential_id: Mapped[int | None] = mapped_column(ForeignKey("credentials.id"))
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|passed|failed|error|cancelled
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)

class RunResult(TS, Base):
    __tablename__ = "run_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    test_case_id: Mapped[int] = mapped_column(ForeignKey("test_cases.id"))
    status: Mapped[str] = mapped_column(String(20))  # queued|running|passed|failed|error|skipped
    mode: Mapped[str | None] = mapped_column(String(20))  # replay|agent|healed
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    steps_log: Mapped[list] = mapped_column(JSON, default=list)  # per-step outcome + screenshot path

class LLMSetting(Base):
    __tablename__ = "llm_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
