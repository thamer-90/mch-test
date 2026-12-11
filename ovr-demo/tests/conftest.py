import secrets,pytest

@pytest.fixture(autouse=True)
def isolated_keys(monkeypatch):
    for var in ("OVR_DB_KEY","OVR_BACKUP_KEY"):
        monkeypatch.setenv(var,secrets.token_hex(32))
