from pydantic_settings import BaseSettings
from sqlalchemy.engine import URL

class Settings(BaseSettings):
    database_url: str = ""  # full override (tests use SQLite); else built from LOCAL_DATABASE_*
    local_database_host: str = "localhost"
    local_database_port: int = 3306
    local_database_username: str = ""
    local_database_password: str = ""
    local_database_name: str = "qa_studio"
    app_secret_key: str
    ollama_url: str = "http://ollama:11434"
    default_model: str = "qwen2.5:3b"
    data_dir: str = "/data"
    static_dir: str = ""  # built frontend; default: <backend>/static (Docker copies frontend/dist there)

    def db_url(self) -> str | URL:
        if self.database_url:
            return self.database_url
        return URL.create("mysql+pymysql", username=self.local_database_username,
                          password=self.local_database_password, host=self.local_database_host,
                          port=self.local_database_port, database=self.local_database_name)

settings = Settings()
