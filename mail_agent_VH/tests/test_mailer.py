"""Unit and integration tests for Virtualizing Humans Mass Mailer."""

from __future__ import annotations

import time
from typing import Any

import httpx
from fastapi.testclient import TestClient

from app.csv_parser import decode_csv_bytes, parse_csv_text
from app.main import app
from app.mailer import ProviderOverrides, ResolvedMailConfig, _build_mime_message, send_single_email
from app.templating import render_email


def test_parse_csv_with_bom_duplicates_and_invalid() -> None:
    raw = (
        "\ufeffFirst Name,Email Address,Company\n"
        "Nandini,nandini@acme.com,Acme AI\n"
        "Arjun,ARJUN@acme.com,Nova\n"
        "Duplicate Arjun,arjun@acme.com,Nova\n"
        "Bad Row,not-an-email,BadCo\n"
        ",noname@example.com,NoNameCo\n"
    ).encode("utf-8")

    text = decode_csv_bytes(raw)
    parsed = parse_csv_text(text)

    assert parsed["detected_firstname_column"] == "First Name"
    assert parsed["detected_email_column"] == "Email Address"
    assert parsed["summary"]["total"] == 5
    assert parsed["summary"]["valid"] == 3
    assert parsed["summary"]["duplicates"] == 1
    assert parsed["summary"]["invalid"] == 1
    assert parsed["summary"]["missing_firstname"] == 1
    assert parsed["rows"][0]["firstname"] == "Nandini"
    assert parsed["rows"][0]["email"] == "nandini@acme.com"


def test_render_email_personalization_and_fallback() -> None:
    recipient = {
        "email": "nandini@example.com",
        "firstname": "Nandini",
        "data": {"First Name": "Nandini", "Company": "Acme <AI>"},
    }
    rendered = render_email(
        "Hello {{Firstname}} from {{company}}",
        "<p>Dear {{firstname}},</p><p>Great meeting you at {{company}}!</p>",
        recipient,
    )
    assert rendered["subject"] == "Hello Nandini from Acme <AI>"
    assert "<p>Dear Nandini,</p>" in rendered["html"]
    assert "Acme &lt;AI&gt;" in rendered["html"]
    assert "Dear Nandini," in rendered["text"]
    assert rendered["missing_placeholders"] == []

    missing_recipient = {"email": "anon@example.com", "firstname": "", "data": {}}
    fallback_rendered = render_email(
        "Hi {{firstname|there}}",
        "<p>Dear {{firstname|there}},</p><p>Tag: {{unknown_tag}}</p>",
        missing_recipient,
    )
    assert fallback_rendered["subject"] == "Hi there"
    assert "<p>Dear there,</p>" in fallback_rendered["html"]
    assert fallback_rendered["missing_placeholders"] == ["unknown_tag"]


def test_mime_message_has_sender_and_multipart() -> None:
    msg = _build_mime_message(
        from_name="Virtualizing Humans",
        from_email="askus@virtualizinghumans.ai",
        to_email="nandini@example.com",
        subject="Great meeting you",
        html_body="<p>Dear Nandini,</p>",
        text_body="Dear Nandini,",
        reply_to="founders@virtualizinghumans.ai",
    )
    assert "askus@virtualizinghumans.ai" in msg["From"]
    assert msg["To"] == "nandini@example.com"
    assert msg["Reply-To"] == "founders@virtualizinghumans.ai"
    assert msg["Date"]
    assert msg.is_multipart()
    html_part = msg.get_body(preferencelist=("html",))
    assert html_part is not None
    assert "<!DOCTYPE html>" in html_part.get_content()


def test_resend_provider_payload_via_mock(monkeypatch: Any) -> None:
    captured: dict[str, Any] = {}

    async def fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        captured["url"] = url
        captured["headers"] = kwargs.get("headers")
        captured["json"] = kwargs.get("json")
        return httpx.Response(200, json={"id": "re_test_123"})

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    import asyncio

    result = asyncio.run(
        send_single_email(
            from_name="Virtualizing Humans",
            from_email="askus@virtualizinghumans.ai",
            to_email="nandini@example.com",
            subject="Hi Nandini",
            html_body="<p>Dear Nandini,</p>",
            text_body="Dear Nandini,",
            overrides=ProviderOverrides(provider="resend", resend_api_key="re_dummy_key"),
        )
    )
    assert result["id"] == "re_test_123"
    assert captured["url"] == "https://api.resend.com/emails"
    assert captured["json"]["to"] == ["nandini@example.com"]
    assert "askus@virtualizinghumans.ai" in captured["json"]["from"]


def test_resend_retries_rate_limit_and_accepts_sending_only_key(monkeypatch: Any) -> None:
    import asyncio
    from app.config import Settings
    from app.mailer import test_mail_connection

    monkeypatch.delenv("MAIL_PROVIDER", raising=False)
    assert Settings.from_env().mail_provider == "smtp"

    attempts = {"count": 0}

    async def fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0.01"}, json={"message": "Rate limit"})
        return httpx.Response(200, json={"id": "re_retry_ok"})

    async def fake_get(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        return httpx.Response(401, json={"message": "This API key is restricted to only send emails"})

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)

    res = asyncio.run(
        send_single_email(
            from_name="Virtualizing Humans",
            from_email="askus@virtualizinghumans.ai",
            to_email="nandini@example.com",
            subject="Hi",
            html_body="<p>Hi</p>",
            text_body="Hi",
            overrides=ProviderOverrides(provider="resend", resend_api_key="re_send_only"),
        )
    )
    assert res["id"] == "re_retry_ok"
    assert attempts["count"] == 2

    conn = asyncio.run(test_mail_connection(ProviderOverrides(provider="resend", resend_api_key="re_send_only")))
    assert conn["ok"] is True
    assert conn["provider"] == "resend"


def test_provider_validation_errors() -> None:
    cfg = ResolvedMailConfig(
        provider="smtp",
        smtp_host="",
        smtp_port=587,
        smtp_username="",
        smtp_password="",
        smtp_use_tls=True,
        smtp_use_ssl=False,
        resend_api_key="",
        sendgrid_api_key="",
    )
    try:
        cfg.validate_for_sending()
        raise AssertionError("Expected ValueError for missing SMTP credentials")
    except ValueError as exc:
        assert "SMTP credentials" in str(exc)


def test_api_end_to_end_dry_run_campaign() -> None:
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        home = client.get("/")
        assert home.status_code == 200
        assert "Virtualizing Humans Mailer" in home.text

        sample_csv = client.get("/api/sample-csv")
        assert sample_csv.status_code == 200
        assert "Nandini" in sample_csv.text

        # Upload CSV
        csv_bytes = b"firstname,email\nNandini,nandini@example.com\nArjun,arjun@example.com\n"
        upload_resp = client.post("/api/parse-csv", files={"file": ("leads.csv", csv_bytes, "text/csv")})
        assert upload_resp.status_code == 200
        parsed = upload_resp.json()
        assert parsed["summary"]["valid"] == 2

        # Preview (with greeting variation active by default)
        preview_resp = client.post(
            "/api/preview",
            json={
                "subject_template": "Hello {{firstname}}",
                "html_template": "<p>Dear {{firstname}},</p>",
                "recipient": parsed["rows"][0],
            },
        )
        assert preview_resp.status_code == 200
        assert preview_resp.json()["subject"] == "Hello Nandini"
        assert "Nandini,</p>" in preview_resp.json()["html"]

        # Send test email in dry_run mode
        test_resp = client.post(
            "/api/send-test",
            json={
                "test_to_email": "manager@virtualizinghumans.ai",
                "from_name": "Virtualizing Humans",
                "from_email": "askus@virtualizinghumans.ai",
                "subject_template": "Hi {{firstname}}",
                "html_template": "<p>Dear {{firstname}},</p>",
                "sample_recipient": parsed["rows"][0],
                "provider_overrides": {"provider": "dry_run"},
            },
        )
        assert test_resp.status_code == 200
        assert test_resp.json()["ok"] is True

        # Launch campaign in dry_run mode
        camp_resp = client.post(
            "/api/campaigns",
            json={
                "from_name": "Virtualizing Humans",
                "from_email": "askus@virtualizinghumans.ai",
                "subject_template": "Hi {{firstname}}",
                "html_template": "<p>Dear {{firstname}},</p>",
                "recipients": parsed["rows"],
                "delay_seconds": 0,
                "provider_overrides": {"provider": "dry_run"},
            },
        )
        assert camp_resp.status_code == 200
        camp_id = camp_resp.json()["id"]

        # Poll until completed
        final_data: dict[str, Any] = {}
        for _ in range(40):
            poll = client.get(f"/api/campaigns/{camp_id}")
            assert poll.status_code == 200
            final_data = poll.json()
            if final_data["status"] == "completed":
                break
            time.sleep(0.05)

        assert final_data["status"] == "completed"
        assert final_data["counts"]["sent"] == 2
        assert final_data["counts"]["failed"] == 0

        report = client.get(f"/api/campaigns/{camp_id}/report")
        assert report.status_code == 200
        assert "Nandini,nandini@example.com,sent" in report.text


def test_settings_load_secrets_directly_from_env(tmp_path: Any, monkeypatch: Any) -> None:
    import app.config as config_mod
    from app.config import Settings

    monkeypatch.setenv("SMTP_PASSWORD", "S#cretP@ss!2026")
    monkeypatch.setenv("SMTP_PASSWORD_B64", "not-valid-base64!!!")
    monkeypatch.setenv("RESEND_API_KEY", "re_env_key")
    monkeypatch.setenv("GEMINI_API_KEY", "gem_env_key")

    loaded = Settings.from_env()
    assert loaded.smtp_password == "S#cretP@ss!2026"
    assert loaded.resend_api_key == "re_env_key"
    assert loaded.gemini_api_key == "gem_env_key"

    # Supports whitespace-padded keys or Render Secret Files under /etc/secrets/
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    monkeypatch.setenv(" SMTP_PASS ", "AliasPass123")
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "SENDGRID_API_KEY").write_text("SG.file_key\n", encoding="utf-8")
    monkeypatch.setattr(config_mod, "RENDER_SECRETS_DIR", secrets_dir)

    loaded_fallback = Settings.from_env()
    assert loaded_fallback.smtp_password == "AliasPass123"
    assert loaded_fallback.sendgrid_api_key == "SG.file_key"


def test_optional_conference_note_templating_and_csv_detection() -> None:
    csv_text = (
        "firstname,email,company,notes\n"
        'Nandini,nandini@acme.com,Acme AI,"Met at GITEX Dubai booth, asked about pilot."\n'
        "Priya,priya@vertex.ai,Vertex AI,\n"
    )
    parsed = parse_csv_text(csv_text)
    assert parsed["detected_note_column"] == "notes"
    assert parsed["summary"]["with_note"] == 1

    html_tmpl = "<p>Dear {{firstname}},</p><p>{{note}}</p><p>Best regards</p>"
    with_note = render_email("Hi {{firstname}}", html_tmpl, parsed["rows"][0])
    assert "Met at GITEX Dubai booth" in with_note["html"]

    without_note = render_email("Hi {{firstname}}", html_tmpl, parsed["rows"][1])
    assert "<p></p>" not in without_note["html"]
    assert without_note["missing_placeholders"] == []
    assert "Dear Priya,\nBest regards" in without_note["text"]


def test_ai_crisp_note_endpoints_local_and_mocked_gemini(monkeypatch: Any) -> None:
    with TestClient(app) as client:
        # Local fallback mode works without external keys
        local_resp = client.post(
            "/api/ai/crisp-note",
            json={
                "raw_note": "- met at booth, interested in digital human avatars for onboarding and Arabic support",
                "firstname": "Nandini",
                "company": "Acme AI",
                "ai_overrides": {"ai_provider": "local"},
            },
        )
        assert local_resp.status_code == 200
        assert local_resp.json()["provider_used"] == "local_fallback"
        assert "GITEX Summit in Dubai" in local_resp.json()["crisped_note"]

        # Mock Gemini API response
        async def fake_gemini_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
            assert "generativelanguage.googleapis.com" in url
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": "It was wonderful discussing digital human onboarding for Acme AI at GITEX Dubai."
                                    }
                                ]
                            }
                        }
                    ]
                },
            )

        monkeypatch.setattr(httpx.AsyncClient, "post", fake_gemini_post)
        batch_resp = client.post(
            "/api/ai/crisp-notes-batch",
            json={
                "items": [
                    {"row_index": 1, "firstname": "Nandini", "company": "Acme AI", "note": "rough note"},
                    {"row_index": 2, "firstname": "Priya", "company": "Vertex AI", "note": ""},
                ],
                "ai_overrides": {"ai_provider": "gemini", "gemini_api_key": "fake_key"},
            },
        )
        assert batch_resp.status_code == 200
        data = batch_resp.json()
        assert data["provider_used"] == "gemini"
        assert data["crisped_count"] == 1
        assert data["results"][1]["skipped"] is True


def test_preview_all_100_emails_with_and_without_notes() -> None:
    recipients = []
    for i in range(1, 101):
        recipients.append(
            {
                "row_index": i,
                "firstname": f"Person{i}",
                "email": f"person{i}@example.com",
                "note": f"Discussed GITEX demo #{i}." if i % 2 == 1 else "",
                "data": {},
            }
        )

    with TestClient(app) as client:
        resp = client.post(
            "/api/preview-all",
            json={
                "subject_template": "Hi {{firstname}}",
                "html_template": "<p>Dear {{firstname}},</p><p>{{note}}</p><p>Thanks!</p>",
                "recipients": recipients,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 100
        assert body["with_note"] == 50
        assert body["without_note"] == 50
        assert body["previews"][0]["has_note"] is True
        assert "Discussed GITEX demo #1." in body["previews"][0]["html"]
        assert body["previews"][1]["has_note"] is False
        assert "<p></p>" not in body["previews"][1]["html"]
        assert body["previews"][99]["firstname"] == "Person100"


def test_headerless_csv_paste_preserves_exact_email() -> None:
    parsed = parse_csv_text("Nandini,nandini@valamm.ai,Valamm.ai")
    assert parsed["headers"] == ["firstname", "email", "company"]
    assert parsed["summary"]["total"] == 1
    assert parsed["summary"]["valid"] == 1
    assert parsed["rows"][0]["firstname"] == "Nandini"
    assert parsed["rows"][0]["email"] == "nandini@valamm.ai"
    assert parsed["rows"][0]["data"]["company"] == "Valamm.ai"

    reversed_parsed = parse_csv_text("nandini@valamm.ai,Nandini")
    assert reversed_parsed["rows"][0]["email"] == "nandini@valamm.ai"
    assert reversed_parsed["rows"][0]["firstname"] == "Nandini"


def test_company_placeholder_fallback_and_shorthand_expansion() -> None:
    org_recipient = {"firstname": "Nandini", "email": "nandini@valamm.ai", "data": {"Organization": "Valamm.ai"}}
    with_co = render_email("Hi", "<p>Help {{company|your team}}</p>", org_recipient)
    assert "Help Valamm.ai" in with_co["html"]

    blank_co = render_email("Hi", "<p>Help {{company|your team}}</p>", {"firstname": "Priya", "email": "p@x.com", "data": {}})
    assert "Help your team" in blank_co["html"]

    with TestClient(app) as client:
        res = client.post(
            "/api/ai/crisp-note",
            json={
                "raw_note": "met @ gitex dubai booth, asked abt arabic + eng support & 15m call",
                "firstname": "Nandini",
                "company": "Valamm.ai",
                "ai_overrides": {"ai_provider": "local"},
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["needs_ai_key"] is True
        assert "about Arabic and English" in body["crisped_note"]
        assert "15-minute" in body["crisped_note"]

        # Verify 3rd-person manager notes convert cleanly to 2nd-person diplomatic phrasing
        third_person_res = client.post(
            "/api/ai/crisp-note",
            json={
                "raw_note": (
                    "he is from odoo, he wants us to do CRM integreation with his partners on AI , "
                    "their in house AI is not as mature , need Virtualizing Humans.AI SABER platform "
                    "to enable their sales cycles while hosted on ODOO and that we can solve for it"
                ),
                "firstname": "Nandini",
                "company": "Valamm.ai",
                "ai_overrides": {"ai_provider": "local"},
            },
        )
        assert third_person_res.status_code == 200
        crisped = third_person_res.json()["crisped_note"]
        assert "he is" not in crisped.lower()
        assert "not as mature" not in crisped.lower()
        assert "integreation" not in crisped.lower()
        assert "your partners" in crisped.lower()
        assert "enhancing your current AI capabilities" in crisped
        assert "Odoo" in crisped


def test_spellcheck_disabled_in_ui_and_company_research_addon(monkeypatch: Any) -> None:
    async def fake_get(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        if "valamm.ai" in url:
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text='<html><head><meta name="description" content="Enterprise AI automation and conversational intelligence platform."></head></html>',
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)

    with TestClient(app) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert 'spellcheck="true"' not in page.text
        assert 'spellcheck="false"' in page.text

        res = client.post(
            "/api/ai/crisp-note",
            json={
                "raw_note": "intrested in custmer onboarding platfrom for their buisness at gitex dubai conferance",
                "firstname": "Nandini",
                "company": "Valamm.ai",
                "email": "nandini@valamm.ai",
                "include_company_addon": True,
                "ai_overrides": {"ai_provider": "local"},
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["company_research"]["summary"] == "Enterprise AI automation and conversational intelligence platform."
        assert "interest" in data["crisped_note"].lower()
        assert "customer" in data["crisped_note"]
        assert "platform" in data["crisped_note"]
        assert "business" in data["crisped_note"]
        assert "Valamm.ai" in data["crisped_note"]
        assert "Valamm.AI" not in data["crisped_note"]
        assert len(data["crisped_note"].split()) <= 60
        assert len(data["crisped_note"]) <= 520


def test_greeting_variation_and_spintax_across_recipients() -> None:
    recipients = [
        {"row_index": i, "firstname": f"Lead{i}", "email": f"lead{i}@company{i}.com", "note": "", "data": {}}
        for i in range(1, 21)
    ]
    tmpl = (
        "<p>Dear {{firstname}},</p>"
        "<p>Thank you so much for stopping by and connecting with us at the GITEX Summit in Dubai!</p>"
    )

    with TestClient(app) as client:
        all_resp = client.post(
            "/api/preview-all",
            json={
                "subject_template": "{Great|Wonderful} meeting you, {{firstname}}",
                "html_template": tmpl,
                "recipients": recipients,
                "vary_greeting": True,
            },
        )
        assert all_resp.status_code == 200
        previews = all_resp.json()["previews"]
        greetings = {p["text"].splitlines()[0].split(" ")[0] for p in previews}
        # Expect multiple distinct greeting starters across 20 recipients
        assert len(greetings) >= 3

        subjects = {p["subject"].split(" ")[0] for p in previews}
        assert subjects == {"Great", "Wonderful"}

        # Single preview matches preview-all deterministically
        single_resp = client.post(
            "/api/preview",
            json={
                "subject_template": "{Great|Wonderful} meeting you, {{firstname}}",
                "html_template": tmpl,
                "recipient": recipients[0],
                "vary_greeting": True,
            },
        )
        assert single_resp.status_code == 200
        assert single_resp.json()["html"] == previews[0]["html"]
        assert single_resp.json()["subject"] == previews[0]["subject"]

        # Disabling vary_greeting keeps literal "Dear"
        fixed_resp = client.post(
            "/api/preview",
            json={
                "subject_template": "Hi {{firstname}}",
                "html_template": tmpl,
                "recipient": recipients[0],
                "vary_greeting": False,
            },
        )
        assert fixed_resp.status_code == 200
        assert fixed_resp.json()["text"].startswith("Dear Lead1,")


def test_50_row_crm_csv_extracts_firstname_company_and_extra_tags() -> None:
    from pathlib import Path

    csv_path = Path(__file__).resolve().parent.parent / "sample_50_crm_leads.csv"
    raw_bytes = csv_path.read_bytes()

    with TestClient(app) as client:
        upload = client.post("/api/parse-csv", files={"file": ("sample_50_crm_leads.csv", raw_bytes, "text/csv")})
        assert upload.status_code == 200
        parsed = upload.json()

        assert parsed["summary"]["total"] == 50
        assert parsed["summary"]["valid"] == 50
        assert parsed["detected_firstname_column"] == "full_name"
        assert parsed["detected_email_column"] == "email"
        assert parsed["detected_company_column"] == "company_account"
        assert parsed["rows"][0]["firstname"] == "Nandini"
        assert parsed["rows"][0]["data"]["full_name"] == "Nandini Sharma"
        assert parsed["rows"][1]["firstname"] == "Arjun"
        assert parsed["rows"][49]["firstname"] == "Deepak"

        preview_all = client.post(
            "/api/preview-all",
            json={
                "subject_template": "{{firstname}} — {{designation}} at {{company}}",
                "html_template": (
                    "<p>Dear {{firstname}},</p>"
                    "<p>Glad to connect with {{full_name}} ({{designation}}, {{department}}) from {{company|your team}}.</p>"
                ),
                "recipients": parsed["rows"],
                "vary_greeting": False,
            },
        )
        assert preview_all.status_code == 200
        previews = preview_all.json()["previews"]
        assert len(previews) == 50
        assert previews[0]["subject"] == "Nandini — Head of AI Partnerships at Valamm.ai"
        assert "Dear Nandini," in previews[0]["html"]
        assert "Nandini Sharma (Head of AI Partnerships, Partnerships) from Valamm.ai." in previews[0]["html"]
        assert previews[49]["subject"] == "Deepak — Managing Director at Summit Enterprise AI"


def test_default_ui_template_renders_msp_one_pager_with_placeholders() -> None:
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    index_html = (root / "static" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "static" / "app.js").read_text(encoding="utf-8")
    subj_match = re.search(r'id="subjectInput"[^>]*value="([^"]+)"', index_html)
    body_match = re.search(r'id="richEditor"[^>]*>(.*?)</div>\s*<textarea', index_html, re.S)
    assert subj_match is not None
    assert body_match is not None

    subject_tmpl = subj_match.group(1)
    html_tmpl = body_match.group(1)

    rendered = render_email(
        subject_tmpl,
        html_tmpl,
        {"row_index": 1, "firstname": "Nandini", "email": "nandini@acme.com", "note": "", "data": {}},
        vary_greeting=False,
    )
    assert rendered["subject"] == "Great connecting at GITEX Dubai, Nandini — VirtualizingHumans.ai"
    assert rendered["missing_placeholders"] == []
    assert "<p>Hi Nandini,</p>" in rendered["html"]
    assert "<p></p>" not in rendered["html"]
    assert "VirtualizingHumans.ai" in rendered["text"]
    assert "SABER platform" in rendered["text"]
    assert "Non Human Identity security" in rendered["text"]
    assert "askus@virtualizinghumans.ai (mailto:" not in rendered["text"]
    assert "askus@virtualizinghumans.ai" in rendered["text"]

    fallback_rendered = render_email(
        subject_tmpl,
        html_tmpl,
        {"row_index": 2, "firstname": "", "email": "team@acme.com", "note": "Asked about SABER.", "data": {}},
        vary_greeting=False,
    )
    assert fallback_rendered["subject"] == "Great connecting at GITEX Dubai, there — VirtualizingHumans.ai"
    assert "<p>Hi there,</p>" in fallback_rendered["html"]
    assert "Asked about SABER." in fallback_rendered["html"]
    assert "DRAFT_1_TEMPLATE" in app_js
    assert "DRAFT_2_TEMPLATE" in app_js
    assert "10. One Platform, Multiple Services, White Label and OEM Ready" in app_js
    assert "WARMUP_TEMPLATE" in app_js


def test_warmup_batch_limit_and_remaining_csv_export() -> None:
    recipients = [
        {"row_index": i, "firstname": f"Lead{i}", "email": f"lead{i}@example.com", "note": "", "data": {"company": f"Co{i}"}}
        for i in range(1, 5)
    ]
    with TestClient(app) as client:
        resp = client.post(
            "/api/campaigns",
            json={
                "from_name": "Virtualizing Humans",
                "from_email": "askus@virtualizinghumans.ai",
                "subject_template": "Hi {{firstname}}",
                "html_template": "<p>Hi {{firstname}},</p>",
                "recipients": recipients,
                "delay_seconds": 0,
                "warmup_pacing": False,
                "batch_limit": 2,
                "provider_overrides": {"provider": "dry_run"},
            },
        )
        assert resp.status_code == 200
        camp_id = resp.json()["id"]

        final_data: dict[str, Any] = {}
        for _ in range(40):
            poll = client.get(f"/api/campaigns/{camp_id}")
            assert poll.status_code == 200
            final_data = poll.json()
            if final_data["status"] == "completed":
                break
            time.sleep(0.05)

        assert final_data["counts"]["sent"] == 2
        assert final_data["counts"]["skipped"] == 2
        assert final_data["counts"]["failed"] == 0

        remaining = client.get(f"/api/campaigns/{camp_id}/remaining-csv")
        assert remaining.status_code == 200
        assert "lead1@example.com" not in remaining.text
        assert "lead2@example.com" not in remaining.text
        assert "Lead3,lead3@example.com,,Co3" in remaining.text
        assert "Lead4,lead4@example.com,,Co4" in remaining.text


def test_email_attachments_across_smtp_resend_and_api(monkeypatch: Any) -> None:
    import asyncio
    import base64
    from app.mailer import EmailAttachment

    sample_bytes = b"%PDF-1.4\nVirtualizing Humans One-Pager\n"
    encoded = base64.b64encode(sample_bytes).decode("ascii")
    att = EmailAttachment(filename="CheckRed_Overview.pdf", content_base64=encoded, content_type="application/pdf")

    # 1. MIME attachment for SMTP
    msg = _build_mime_message(
        from_name="Virtualizing Humans",
        from_email="askus@virtualizinghumans.ai",
        to_email="nandini@example.com",
        subject="Overview",
        html_body="<p>Hi Nandini,</p>",
        text_body="Hi Nandini,",
        attachments=[att],
    )
    attached_parts = list(msg.iter_attachments())
    assert len(attached_parts) == 1
    assert attached_parts[0].get_filename() == "CheckRed_Overview.pdf"
    assert attached_parts[0].get_payload(decode=True) == sample_bytes

    # 2. Resend payload attachment
    captured: dict[str, Any] = {}

    async def fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        captured["json"] = kwargs.get("json")
        return httpx.Response(200, json={"id": "re_att_123"})

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    res = asyncio.run(
        send_single_email(
            from_name="Virtualizing Humans",
            from_email="askus@virtualizinghumans.ai",
            to_email="nandini@example.com",
            subject="Overview",
            html_body="<p>Hi</p>",
            text_body="Hi",
            attachments=[att],
            overrides=ProviderOverrides(provider="resend", resend_api_key="re_key"),
        )
    )
    assert res["id"] == "re_att_123"
    assert captured["json"]["attachments"] == [
        {
            "filename": "CheckRed_Overview.pdf",
            "content": encoded,
            "contentType": "application/pdf",
        }
    ]

    # 3. API send-test & campaign accept attachments and reject invalid base64
    with TestClient(app) as client:
        test_ok = client.post(
            "/api/send-test",
            json={
                "test_to_email": "manager@virtualizinghumans.ai",
                "from_name": "Virtualizing Humans",
                "from_email": "askus@virtualizinghumans.ai",
                "subject_template": "Hi {{firstname}}",
                "html_template": "<p>Hi {{firstname}},</p>",
                "sample_recipient": {"firstname": "Nandini", "email": "nandini@example.com", "data": {}},
                "attachments": [att.model_dump()],
                "provider_overrides": {"provider": "dry_run"},
            },
        )
        assert test_ok.status_code == 200
        assert test_ok.json()["provider_result"]["attachments"] == 1

        bad_att = client.post(
            "/api/campaigns",
            json={
                "from_name": "Virtualizing Humans",
                "from_email": "askus@virtualizinghumans.ai",
                "subject_template": "Hi",
                "html_template": "<p>Hi</p>",
                "recipients": [{"row_index": 1, "firstname": "Nandini", "email": "n@example.com", "data": {}}],
                "attachments": [{"filename": "bad.pdf", "content_base64": "not-valid!!!"}],
                "provider_overrides": {"provider": "dry_run"},
            },
        )
        assert bad_att.status_code == 400


def test_ai_crisp_note_uses_surrounding_context_and_vh_alignment(monkeypatch: Any) -> None:
    captured_prompt: dict[str, str] = {}

    async def fake_gemini_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        captured_prompt["text"] = kwargs["json"]["contents"][0]["parts"][0]["text"]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": (
                                        "Following up on our discussion around enterprise workflow automation, "
                                        "with Acme AI's focus on logistics orchestration, VirtualizingHumans.ai can provide "
                                        "aligned role-based AI agents and security services to support your team."
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    async def fake_get(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        if "acme.ai" in url:
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text='<html><head><meta name="description" content="Enterprise supply chain and logistics automation software."></head></html>',
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_gemini_post)
    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)

    prev_para = "Thank you for taking the time to visit our stall at GITEX Dubai. It was a pleasure connecting with you."
    next_para = "At VirtualizingHumans.ai, we build and secure role-based AI agents through our SABER platform."

    with TestClient(app) as client:
        # 1. Verify Gemini prompt receives surrounding context & alignment instruction
        gem_resp = client.post(
            "/api/ai/crisp-note",
            json={
                "raw_note": "interested in automating ops workflows",
                "firstname": "Nandini",
                "company": "Acme AI",
                "email": "nandini@acme.ai",
                "preceding_context": prev_para,
                "following_context": next_para,
                "ai_overrides": {"ai_provider": "gemini", "gemini_api_key": "fake_key"},
            },
        )
        assert gem_resp.status_code == 200
        assert prev_para in captured_prompt["text"]
        assert next_para in captured_prompt["text"]
        assert "Posture Management" in captured_prompt["text"]

        # 2. Verify local fallback avoids repeating GITEX opening when prev_para has it and adds posture management alignment
        loc_resp = client.post(
            "/api/ai/crisp-note",
            json={
                "raw_note": "interested in automating ops workflows",
                "firstname": "Nandini",
                "company": "Acme AI",
                "email": "nandini@acme.ai",
                "preceding_context": prev_para,
                "following_context": next_para,
                "ai_overrides": {"ai_provider": "local"},
            },
        )
        assert loc_resp.status_code == 200
        note = loc_resp.json()["crisped_note"]
        assert note.startswith("Following up on our conversation regarding")
        assert "Posture Management" in note
        assert "attached docs" not in note
        assert "Acme AI" in note
        assert len(note.split()) <= 60


def test_ui_exposes_csv_append_manual_row_and_note_persistence_controls() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    index_html = (root / "static" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "static" / "app.js").read_text(encoding="utf-8")

    # Separate preset container from mergeTagsBar so renderMergeTagChips doesn't wipe preset buttons
    assert 'id="templatePresetsBar"' in index_html
    assert 'id="presetDraft2Btn"' in index_html
    assert 'id="presetDraft1Btn"' in index_html
    assert 'id="addRowBtn"' in index_html
    assert 'id="clearListBtn"' in index_html
    assert 'id="replaceExistingCsvCheckbox"' in index_html
    assert 'id="saveSingleNoteBtn"' in index_html
    assert 'id="saveAllNotesBtn"' in index_html
    assert 'id="clearSavedNotesBtn"' in index_html

    assert "NOTES_STORAGE_KEY" in app_js
    assert "RECIPIENTS_STORAGE_KEY" in app_js
    assert "loadStoredRecipientsState" in app_js


def test_ai_generates_contextual_note_for_blank_research_or_general_enquiry(monkeypatch: Any) -> None:
    captured_prompts: list[str] = []

    async def fake_gemini_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        captured_prompts.append(kwargs["json"]["contents"][0]["parts"][0]["text"])
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": (
                                        "It was great connecting at GITEX Dubai to discuss your digital operations. "
                                        "With CloudBank focused on cloud banking infrastructure, keeping configurations and "
                                        "compliance aligned gets complex. Our Posture Management keeps your estate audit-ready. "
                                        "You can review the ten specific services listed below along with the attached datasheets for more details."
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    async def fake_get(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        if "cloudbank.com" in url:
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text='<html><head><meta name="description" content="Cloud banking infrastructure, SOC 2 compliance, and SaaS workflows."></head></html>',
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_gemini_post)
    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)

    with TestClient(app) as client:
        # 1. Local fallback auto-drafts from CheckRed CSPM/Compliance docs when raw_note is "general enquiry"
        msp_resp = client.post(
            "/api/ai/crisp-note",
            json={
                "raw_note": "general enquiry",
                "firstname": "Nandini",
                "company": "CloudBank",
                "email": "nandini@cloudbank.com",
                "preceding_context": "Thank you for visiting our stall at GITEX Dubai.",
                "following_context": "At Virtualizing Humans, powered by CheckRed Security, we deliver SSPM, DNSPM, CNAPP, and Compliance Management.",
                "ai_overrides": {"ai_provider": "local"},
            },
        )
        assert msp_resp.status_code == 200
        msp_note = msp_resp.json()["crisped_note"]
        assert "CloudBank" in msp_note
        assert "Posture Management" in msp_note or "IT Compliance" in msp_note
        assert "audit-ready" in msp_note
        assert "attached" not in msp_note.lower()
        assert len(msp_note.split()) <= 60

        # 2. Local fallback emphasizes company contextual research + posture management even on Draft 2 when raw_note is blank
        agent_resp = client.post(
            "/api/ai/crisp-note",
            json={
                "raw_note": "",
                "firstname": "Nandini",
                "company": "CloudBank",
                "email": "nandini@cloudbank.com",
                "preceding_context": "Thank you for taking the time to visit our stall at GITEX Dubai.",
                "following_context": "At VirtualizingHumans.ai, we build and secure role-based AI agents on our SABER platform.",
                "allow_blank_research": True,
                "ai_overrides": {"ai_provider": "local"},
            },
        )
        assert agent_resp.status_code == 200
        agent_note = agent_resp.json()["crisped_note"]
        assert "CloudBank" in agent_note
        assert "Posture Management" in agent_note or "Compliance" in agent_note
        assert "audit-ready" in agent_note
        assert "attached" not in agent_note.lower()
        assert "VirtualizingHumans.ai" not in agent_note
        assert len(agent_note.split()) <= 60

        # 3. Gemini prompt includes strictly the 4 CheckRed datasheets and output strips redundant GITEX/boilerplate lines
        gem_resp = client.post(
            "/api/ai/crisp-note",
            json={
                "raw_note": "research",
                "firstname": "Nandini",
                "company": "CloudBank",
                "email": "nandini@cloudbank.com",
                "preceding_context": "Thanks for stopping by the Virtualizing Humans stall at GITEX Dubai, it was a pleasure meeting you.",
                "ai_overrides": {"ai_provider": "gemini", "gemini_api_key": "fake_key"},
            },
        )
        assert gem_resp.status_code == 200
        gem_note = gem_resp.json()["crisped_note"]
        assert "GITEX" not in gem_note
        assert "listed below" not in gem_note
        assert "attached datasheets" not in gem_note
        assert "Posture Management" in gem_note
        assert captured_prompts
        prompt_sent = captured_prompts[0]
        assert "900+ automated security controls" in prompt_sent
        assert "1,200+ automated policy controls" in prompt_sent
        assert "20+ compliance frameworks" in prompt_sent
        assert "Post-Quantum Cryptography (PQC)" in prompt_sent
        assert "ANVIL AI red teaming" not in prompt_sent


def test_imap_sent_sync_and_graceful_fallback(monkeypatch: Any) -> None:
    import asyncio
    import imaplib
    from app import mailer as mailer_mod

    assert mailer_mod._derive_imap_host("smtp.hostinger.com") == "imap.hostinger.com"
    assert mailer_mod._derive_imap_host("smtp.hostinger.com", "mail.custom.com") == "mail.custom.com"
    assert mailer_mod._derive_imap_host("custom-relay.local") == ""

    sent_actions: list[dict[str, Any]] = []

    class FakeSMTP:
        def send_message(self, msg: Any) -> None:
            sent_actions.append({"smtp_to": msg["To"], "subject": msg["Subject"]})

        def quit(self) -> None:
            pass

    class FakeIMAP:
        def __init__(self, host: str, port: int, timeout: int = 20, ssl_context: Any = None) -> None:
            sent_actions.append({"imap_host": host, "imap_port": port})

        def login(self, user: str, password: str) -> tuple[str, list[bytes]]:
            return ("OK", [b"Logged in"])

        def list(self) -> tuple[str, list[bytes]]:
            return ("OK", [b'(\\HasNoChildren) "." "INBOX"', b'(\\HasNoChildren \\Sent) "." "INBOX.Sent"'])

        def append(self, mailbox: str, flags: str, date_time: Any, message: bytes) -> tuple[str, list[bytes]]:
            sent_actions.append({"imap_mailbox": mailbox, "flags": flags, "size": len(message)})
            return ("OK", [b"APPEND completed"])

        def logout(self) -> tuple[str, list[bytes]]:
            return ("BYE", [b"Logging out"])

    monkeypatch.setattr(mailer_mod, "_open_smtp_connection", lambda cfg: FakeSMTP())
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)

    cfg = ResolvedMailConfig(
        provider="smtp",
        smtp_host="smtp.hostinger.com",
        smtp_port=465,
        smtp_username="askus@virtualizinghumans.ai",
        smtp_password="secret",
        smtp_use_tls=False,
        smtp_use_ssl=True,
        resend_api_key="",
        sendgrid_api_key="",
        imap_save_sent=True,
        imap_host="imap.hostinger.com",
        imap_port=993,
    )

    async def _run() -> dict[str, Any]:
        async with mailer_mod.MailSession(cfg) as session:
            return await session.send(
                from_name="Virtualizing Humans",
                from_email="askus@virtualizinghumans.ai",
                to_email="tafar@odoo.com",
                subject="Great meeting you",
                html_body="<p>Hi Tafar</p>",
                text_body="Hi Tafar",
            )

    res = asyncio.run(_run())
    assert res["mode"] == "smtp"
    assert res["saved_to_sent"] is True
    assert any(a.get("imap_mailbox") == '"INBOX.Sent"' for a in sent_actions)

    # If IMAP fails, SMTP sending must still succeed cleanly
    class FailingIMAP(FakeIMAP):
        def login(self, user: str, password: str) -> tuple[str, list[bytes]]:
            raise imaplib.IMAP4.error("IMAP temporarily disabled")

    monkeypatch.setattr(imaplib, "IMAP4_SSL", FailingIMAP)
    res_fallback = asyncio.run(_run())
    assert res_fallback["mode"] == "smtp"
    assert res_fallback["saved_to_sent"] is False


def test_campaign_persists_local_report_csv(tmp_path: Any) -> None:
    import asyncio
    from app.campaigns import CampaignStore

    store = CampaignStore(reports_dir=tmp_path)

    async def _run() -> Any:
        camp = await store.start_campaign(
            from_name="Virtualizing Humans",
            from_email="askus@virtualizinghumans.ai",
            reply_to="askus@virtualizinghumans.ai",
            subject_template="Hi {{firstname}}",
            html_template="<p>Hello {{firstname}}</p>",
            recipients_payload=[
                {"row_index": 1, "firstname": "Tafar", "email": "tafar@odoo.com", "note": "", "data": {}},
            ],
            delay_seconds=0,
            overrides=ProviderOverrides(provider="dry_run"),
        )
        for _ in range(40):
            if camp.status not in {"queued", "sending"}:
                break
            await asyncio.sleep(0.05)
        return camp

    camp = asyncio.run(_run())
    assert camp.status == "completed"
    assert camp.report_file is not None
    saved_files = list(tmp_path.glob("*_report.csv"))
    assert len(saved_files) == 1
    csv_text = saved_files[0].read_text(encoding="utf-8")
    assert "Tafar,tafar@odoo.com,sent" in csv_text
