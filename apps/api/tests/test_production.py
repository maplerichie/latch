import httpx
import pytest
import altcha

from app.config import Settings
from app.main import validate_production_settings
from app.services import email as email_service


def production_settings(**overrides) -> Settings:
    values = {
        "environment": "production",
        "app_base_url": "https://latch.test",
        "secret_key": "s" * 32,
        "expose_dev_tokens": False,
        "resend_api_key": "resend-test-key",
        "email_from": "Latch <verify@latch.test>",
        "captcha_provider": "altcha",
        "altcha_hmac_key": "h" * 32,
        "altcha_key_secret": "k" * 32,
    }
    values.update(overrides)
    return Settings(**values)


def test_production_settings_accept_resend_and_altcha():
    validate_production_settings(production_settings())


@pytest.mark.parametrize("override", [
    {"secret_key": "development-only-change-me"},
    {"secret_key": "replace-with-32-plus-random-characters"},
    {"app_base_url": "http://latch.test"},
    {"resend_api_key": "", "smtp_host": ""},
    {"email_from": "Latch <no-reply@example.com>"},
    {"altcha_hmac_key": "short"},
    {"captcha_provider": "disabled"},
    {"ads_provider": "adsense"},
    {"ads_provider": "unknown"},
])
def test_production_settings_fail_closed(override):
    with pytest.raises(RuntimeError):
        validate_production_settings(production_settings(**override))


def test_resend_sends_verification_over_https(monkeypatch):
    settings = production_settings(environment="development", app_base_url="https://latch.test")
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)
    calls = []

    class Response:
        def raise_for_status(self):
            return None

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return Response()

    monkeypatch.setattr(email_service.httpx, "post", post)
    email_service.send_verification_email("person@example.net", "raw-token")

    url, request = calls[0]
    assert url == "https://api.resend.com/emails"
    assert request["headers"]["Authorization"] == "Bearer resend-test-key"
    assert request["json"]["from"] == "Latch <verify@latch.test>"
    assert request["json"]["to"] == ["person@example.net"]
    assert "https://latch.test/verify?token=raw-token" in request["json"]["text"]


def test_resend_failure_does_not_expose_credentials(monkeypatch):
    settings = production_settings(environment="development")
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)

    def post(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(email_service.httpx, "post", post)
    with pytest.raises(RuntimeError, match="Resend email delivery failed") as error:
        email_service.send_verification_email("person@example.net", "raw-token")
    assert "resend-test-key" not in str(error.value)


def test_altcha_signup_rejects_replayed_solutions(client, monkeypatch):
    monkeypatch.setenv("CAPTCHA_PROVIDER", "altcha")
    monkeypatch.setenv("ALTCHA_HMAC_KEY", "h" * 32)
    monkeypatch.setenv("ALTCHA_KEY_SECRET", "k" * 32)
    monkeypatch.setenv("ALTCHA_COST", "100")
    from app.config import get_settings
    get_settings.cache_clear()

    response = client.get("/api/auth/altcha-challenge")
    assert response.status_code == 200
    challenge = altcha.Challenge.from_dict(response.json())
    solution = altcha.solve_challenge(challenge)
    assert solution is not None
    payload = altcha.Payload(challenge, solution).to_base64()

    registered = client.post("/api/auth/register", json={
        "email": "altcha@example.com",
        "password": "correct-horse-42",
        "captcha_token": payload,
    })
    assert registered.status_code == 201, registered.text
    replayed = client.post("/api/auth/register", json={
        "email": "altcha-replay@example.com",
        "password": "correct-horse-42",
        "captcha_token": payload,
    })
    assert replayed.status_code == 400
    assert replayed.json()["detail"]["code"] == "captcha_failed"


def test_resend_verification_is_generic_and_schedules_only_pending_accounts(client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.routers.auth.send_verification_email", lambda email, token: sent.append((email, token)))
    registered = client.post("/api/auth/register", json={
        "email": "pending-resend@example.com",
        "password": "correct-horse-42",
    })
    assert registered.status_code == 201
    assert len(sent) == 1

    response = client.post("/api/auth/resend-verification", json={"email": "pending-resend@example.com"})
    assert response.status_code == 200
    assert len(sent) == 2
    unknown = client.post("/api/auth/resend-verification", json={"email": "unknown@example.com"})
    assert unknown.status_code == 200
    assert unknown.json() == response.json()
    assert len(sent) == 2
