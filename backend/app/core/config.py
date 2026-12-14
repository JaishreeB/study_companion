from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "Study Companion"
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = "supersecretkeychangeinproduction"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 11520
    DATABASE_URL: str = "sqlite:///./study_companion.db"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    LLM_MODEL: str = "gemma:2b"
    EMBEDDING_MODEL: str = "nomic-embed-text"

    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()