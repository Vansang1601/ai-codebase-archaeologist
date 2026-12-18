from app.config import Settings, _local_oauth


def test_development_fallback_only_reads_complete_oauth_pairs(tmp_path, monkeypatch):
    (tmp_path / "backend").mkdir()
    (tmp_path / ".env").write_text(
        "GITHUB_CLIENT_ID=fixture_id\nGITHUB_CLIENT_SECRET=fixture_value\n"
        "GOOGLE_CLIENT_ID=partial\nLLM_MODEL=do_not_use\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path / "backend")
    base = Settings.model_construct(environment="development", llm_model="local")
    result = _local_oauth(base, tmp_path)
    assert result.auth_github_id == result.github_client_id == "fixture_id"
    assert result.auth_github_secret == result.github_client_secret == "fixture_value"
    assert not result.auth_google_id
    assert result.llm_model == "local"
    explicit = base.model_copy(update={"github_client_id": ""})
    assert not _local_oauth(explicit, tmp_path).auth_github_id
    production = base.model_copy(update={"environment": "production"})
    assert _local_oauth(production, tmp_path) is production
    monkeypatch.chdir(tmp_path)
    assert _local_oauth(base, tmp_path) is base
