import pytest

from app.config import ConfigError, load_settings


AUTH = "https://ep-x.neonauth.c-2.sa-east-1.aws.neon.tech/neondb/auth"
DATA = "https://ep-x.apirest.c-2.sa-east-1.aws.neon.tech/neondb/rest/v1"


@pytest.fixture(autouse=True)
def neon_env(monkeypatch):
    monkeypatch.setenv("NEON_AUTH_URL", AUTH)
    monkeypatch.setenv("NEON_DATA_API_URL", DATA)


def test_reads_token_and_defaults(monkeypatch):
    monkeypatch.setenv("TMDB_TOKEN", "abc")
    s = load_settings(env_file=None)
    assert s.tmdb_token.get_secret_value() == "abc"
    assert (s.tmdb_region, s.tmdb_language, s.log_level) == ("BR", "pt-BR", "INFO")


def test_missing_token_raises(monkeypatch):
    monkeypatch.delenv("TMDB_TOKEN", raising=False)
    with pytest.raises(ConfigError, match="TMDB_TOKEN não definido. Copie .env.example para .env e preencha o token."):
        load_settings(env_file=None)


def test_blank_token_raises(monkeypatch):
    monkeypatch.setenv("TMDB_TOKEN", "   ")
    with pytest.raises(ConfigError):
        load_settings(env_file=None)


@pytest.mark.parametrize("var", ["NEON_AUTH_URL", "NEON_DATA_API_URL"])
def test_missing_neon_raises(monkeypatch, var):
    monkeypatch.setenv("TMDB_TOKEN", "abc")
    monkeypatch.setenv(var, "")
    with pytest.raises(ConfigError, match="NEON_AUTH_URL e NEON_DATA_API_URL não definidos. Veja o README."):
        load_settings(env_file=None)


@pytest.mark.parametrize("value", [DATA, DATA + "/", " " + DATA + " ", DATA.removesuffix("/rest/v1")])
def test_data_api_url_is_normalized_to_rest_v1(monkeypatch, value):
    monkeypatch.setenv("TMDB_TOKEN", "abc")
    monkeypatch.setenv("NEON_DATA_API_URL", value)
    s = load_settings(env_file=None)
    assert s.neon_data_api_url == DATA and s.neon_auth_url == AUTH
