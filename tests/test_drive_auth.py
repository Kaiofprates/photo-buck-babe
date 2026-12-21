import stat
from types import SimpleNamespace

import pytest
from google.auth.exceptions import RefreshError

from photo_buck_babe import drive_auth
from photo_buck_babe.exceptions import GoogleDriveError


class FakeCreds:
    def __init__(self, valid=True, expired=False, refresh_token="r", refresh_error=False):
        self.valid, self.expired, self.refresh_token = valid, expired, refresh_token
        self.refresh_error = refresh_error
        self.refreshed = False

    def refresh(self, request):
        if self.refresh_error:
            raise RefreshError("revogado")
        self.refreshed, self.valid = True, True

    def to_json(self):
        return '{"token": "t"}'


@pytest.fixture
def paths(tmp_path):
    return tmp_path / "credentials.json", tmp_path / "sub" / "token.json"


def stub_token(monkeypatch, creds):
    monkeypatch.setattr(
        drive_auth.Credentials, "from_authorized_user_file", lambda path, scopes: creds
    )


def stub_flow(monkeypatch, creds):
    flow = SimpleNamespace(run_local_server=lambda port: creds)
    monkeypatch.setattr(
        drive_auth.InstalledAppFlow, "from_client_secrets_file", lambda path, scopes: flow
    )


def test_valid_token_is_reused(monkeypatch, paths):
    cred_path, token_path = paths
    token_path.parent.mkdir()
    token_path.write_text("{}")
    creds = FakeCreds()
    stub_token(monkeypatch, creds)
    assert drive_auth.get_credentials(cred_path, token_path) is creds


def test_expired_token_is_refreshed_and_saved_privately(monkeypatch, paths):
    cred_path, token_path = paths
    token_path.parent.mkdir()
    token_path.write_text("{}")
    creds = FakeCreds(valid=False, expired=True)
    stub_token(monkeypatch, creds)
    assert drive_auth.get_credentials(cred_path, token_path) is creds
    assert creds.refreshed
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600  # só o dono lê


def test_revoked_refresh_token_falls_back_to_consent(monkeypatch, paths):
    cred_path, token_path = paths
    token_path.parent.mkdir()
    token_path.write_text("{}")
    cred_path.write_text("{}")
    stub_token(monkeypatch, FakeCreds(valid=False, expired=True, refresh_error=True))
    fresh = FakeCreds()
    stub_flow(monkeypatch, fresh)
    assert drive_auth.get_credentials(cred_path, token_path) is fresh
    assert token_path.read_text() == '{"token": "t"}'


def test_first_run_opens_consent_flow_and_creates_token_dir(monkeypatch, paths):
    cred_path, token_path = paths
    cred_path.write_text("{}")
    fresh = FakeCreds()
    stub_flow(monkeypatch, fresh)
    assert drive_auth.get_credentials(cred_path, token_path) is fresh
    assert token_path.exists()


def test_missing_credentials_file_is_a_clear_error(paths):
    cred_path, token_path = paths
    with pytest.raises(GoogleDriveError, match="credentials.json"):
        drive_auth.get_credentials(cred_path, token_path)


def test_scope_is_read_only():
    assert drive_auth.SCOPES == ["https://www.googleapis.com/auth/drive.readonly"]
