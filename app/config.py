from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

MISSING_TOKEN_MESSAGE = "TMDB_TOKEN não definido. Copie .env.example para .env e preencha o token."
MISSING_NEON_MESSAGE = "NEON_AUTH_URL e NEON_DATA_API_URL não definidos. Veja o README."


class ConfigError(RuntimeError):
    pass


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file_encoding="utf-8", extra="ignore")

    tmdb_token: SecretStr
    tmdb_region: str = "BR"
    tmdb_language: str = "pt-BR"
    log_level: str = "INFO"
    database_path: str = "data/catalogo.db"  # só a importação usa (fase 2b)
    neon_auth_url: str = ""
    neon_data_api_url: str = ""
    supabase_url: str = ""  # só a importação do dono (Supabase -> Neon) usa
    supabase_publishable_key: str = ""
    supabase_secret_key: SecretStr | None = None  # só para a importação e os testes de contrato


def load_settings(env_file: str | None = ".env") -> Settings:
    try:
        settings = Settings(_env_file=env_file)
    except ValidationError as exc:
        raise ConfigError(MISSING_TOKEN_MESSAGE) from exc
    if not settings.tmdb_token.get_secret_value().strip():
        raise ConfigError(MISSING_TOKEN_MESSAGE)
    if not settings.neon_auth_url.strip() or not settings.neon_data_api_url.strip():
        raise ConfigError(MISSING_NEON_MESSAGE)
    settings.neon_auth_url = settings.neon_auth_url.strip().rstrip("/")
    settings.neon_data_api_url = settings.neon_data_api_url.strip().rstrip("/")
    if not settings.neon_data_api_url.endswith("/rest/v1"):  # o app chama /rpc e as tabelas a partir daí
        settings.neon_data_api_url += "/rest/v1"
    return settings
