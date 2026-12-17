"""FastAPI server for the Virtualizing Humans Mass Mailer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.ai_crisper import AIOverrides, crisp_conference_note, crisp_notes_batch
from app.campaigns import campaign_store
from app.config import settings
from app.csv_parser import decode_csv_bytes, parse_csv_text
from app.mailer import EmailAttachment, ProviderOverrides, send_single_email, test_mail_connection
from app.templating import render_email

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
SAMPLE_CSV_PATH = BASE_DIR / "sample_recipients.csv"

app = FastAPI(title="Virtualizing Humans Mass Mailer", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ParseCsvTextRequest(BaseModel):
    csv_text: str
    email_column: str | None = None
    firstname_column: str | None = None
    note_column: str | None = None


class CrispNoteRequest(BaseModel):
    raw_note: str = ""
    firstname: str = ""
    company: str = ""
    email: str = ""
    event_name: str = "GITEX Summit in Dubai"
    include_company_addon: bool = True
    preceding_context: str = ""
    following_context: str = ""
    allow_blank_research: bool = True
    ai_overrides: AIOverrides | None = None


class CrispBatchRequest(BaseModel):
    items: list[dict[str, Any]]
    event_name: str = "GITEX Summit in Dubai"
    include_company_addon: bool = True
    preceding_context: str = ""
    following_context: str = ""
    ai_overrides: AIOverrides | None = None


class PreviewRequest(BaseModel):
    subject_template: str
    html_template: str
    recipient: dict[str, Any]
    vary_greeting: bool = True


class PreviewAllRequest(BaseModel):
    subject_template: str
    html_template: str
    recipients: list[dict[str, Any]]
    vary_greeting: bool = True


class SendTestRequest(BaseModel):
    test_to_email: str
    from_name: str = Field(default_factory=lambda: settings.default_from_name)
    from_email: str = Field(default_factory=lambda: settings.default_from_email)
    reply_to: str | None = None
    subject_template: str
    html_template: str
    sample_recipient: dict[str, Any]
    vary_greeting: bool = True
    attachments: list[EmailAttachment] = Field(default_factory=list)
    provider_overrides: ProviderOverrides | None = None


class StartCampaignRequest(BaseModel):
    from_name: str = Field(default_factory=lambda: settings.default_from_name)
    from_email: str = Field(default_factory=lambda: settings.default_from_email)
    reply_to: str | None = None
    subject_template: str
    html_template: str
    recipients: list[dict[str, Any]]
    delay_seconds: float | None = None
    vary_greeting: bool = True
    warmup_pacing: bool = False
    batch_limit: int | None = None
    attachments: list[EmailAttachment] = Field(default_factory=list)
    provider_overrides: ProviderOverrides | None = None


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config")
async def get_config() -> dict[str, Any]:
    return settings.to_public_dict()


@app.get("/api/sample-csv")
async def download_sample_csv() -> Response:
    if SAMPLE_CSV_PATH.exists():
        content = SAMPLE_CSV_PATH.read_text(encoding="utf-8")
    else:
        content = "firstname,email,company\nNandini,nandini@example.com,Acme AI\nArjun,arjun@example.com,Nova Labs\n"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sample_recipients.csv"'},
    )


@app.post("/api/parse-csv")
async def parse_csv_upload(
    file: UploadFile = File(...),
    email_column: str | None = Form(default=None),
    firstname_column: str | None = Form(default=None),
    note_column: str | None = Form(default=None),
) -> dict[str, Any]:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")
    try:
        text = decode_csv_bytes(raw)
        return parse_csv_text(
            text,
            email_column=email_column,
            firstname_column=firstname_column,
            note_column=note_column,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/parse-csv-text")
async def parse_csv_raw_text(payload: ParseCsvTextRequest) -> dict[str, Any]:
    try:
        return parse_csv_text(
            payload.csv_text,
            email_column=payload.email_column,
            firstname_column=payload.firstname_column,
            note_column=payload.note_column,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/ai/crisp-note")
async def api_crisp_note(payload: CrispNoteRequest) -> dict[str, Any]:
    try:
        return await crisp_conference_note(
            raw_note=payload.raw_note,
            firstname=payload.firstname,
            company=payload.company,
            email=payload.email,
            event_name=payload.event_name,
            include_company_addon=payload.include_company_addon,
            preceding_context=payload.preceding_context,
            following_context=payload.following_context,
            allow_blank_research=payload.allow_blank_research,
            overrides=payload.ai_overrides,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/ai/crisp-notes-batch")
async def api_crisp_notes_batch(payload: CrispBatchRequest) -> dict[str, Any]:
    try:
        return await crisp_notes_batch(
            payload.items,
            event_name=payload.event_name,
            include_company_addon=payload.include_company_addon,
            preceding_context=payload.preceding_context,
            following_context=payload.following_context,
            overrides=payload.ai_overrides,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/preview")
async def preview_email(payload: PreviewRequest) -> dict[str, Any]:
    return render_email(
        payload.subject_template,
        payload.html_template,
        payload.recipient,
        vary_greeting=payload.vary_greeting,
    )


@app.post("/api/preview-all")
async def preview_all_emails(payload: PreviewAllRequest) -> dict[str, Any]:
    previews: list[dict[str, Any]] = []
    with_note_count = 0
    without_note_count = 0
    missing_placeholders_count = 0

    for idx, rec in enumerate(payload.recipients, start=1):
        rendered = render_email(
            payload.subject_template,
            payload.html_template,
            rec,
            vary_greeting=payload.vary_greeting,
        )
        note_text = str(rec.get("note", "") or "").strip()
        has_note = bool(note_text)
        if has_note:
            with_note_count += 1
        else:
            without_note_count += 1
        if rendered["missing_placeholders"]:
            missing_placeholders_count += 1

        previews.append(
            {
                "row_index": rec.get("row_index", idx),
                "firstname": str(rec.get("firstname", "") or "").strip(),
                "email": str(rec.get("email", "") or "").strip(),
                "note": note_text,
                "has_note": has_note,
                "subject": rendered["subject"],
                "html": rendered["html"],
                "text": rendered["text"],
                "missing_placeholders": rendered["missing_placeholders"],
            }
        )

    return {
        "total": len(previews),
        "with_note": with_note_count,
        "without_note": without_note_count,
        "missing_placeholders_count": missing_placeholders_count,
        "previews": previews,
    }


@app.post("/api/test-connection")
async def test_connection(overrides: ProviderOverrides | None = None) -> dict[str, Any]:
    try:
        return await test_mail_connection(overrides)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/send-test")
async def send_test(payload: SendTestRequest) -> dict[str, Any]:
    if not payload.test_to_email.strip() or "@" not in payload.test_to_email:
        raise HTTPException(status_code=400, detail="Please enter a valid test email address.")
    if not payload.subject_template.strip():
        raise HTTPException(status_code=400, detail="Email subject cannot be empty.")

    rendered = render_email(
        payload.subject_template,
        payload.html_template,
        payload.sample_recipient,
        vary_greeting=payload.vary_greeting,
    )
    try:
        result = await send_single_email(
            from_name=payload.from_name,
            from_email=payload.from_email,
            to_email=payload.test_to_email.strip(),
            subject=f"[TEST] {rendered['subject']}",
            html_body=rendered["html"],
            text_body=rendered["text"],
            reply_to=payload.reply_to or payload.from_email,
            attachments=payload.attachments,
            overrides=payload.provider_overrides,
        )
        return {"ok": True, "rendered": rendered, "provider_result": result}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/campaigns")
async def create_campaign(payload: StartCampaignRequest) -> dict[str, Any]:
    if not payload.from_email.strip() or "@" not in payload.from_email:
        raise HTTPException(status_code=400, detail="Please provide a valid sender email address.")
    if not payload.subject_template.strip():
        raise HTTPException(status_code=400, detail="Email subject cannot be empty.")
    if not payload.html_template.strip():
        raise HTTPException(status_code=400, detail="Email body cannot be empty.")

    try:
        campaign = await campaign_store.start_campaign(
            from_name=payload.from_name,
            from_email=payload.from_email,
            reply_to=payload.reply_to or payload.from_email,
            subject_template=payload.subject_template,
            html_template=payload.html_template,
            recipients_payload=payload.recipients,
            delay_seconds=payload.delay_seconds,
            vary_greeting=payload.vary_greeting,
            warmup_pacing=payload.warmup_pacing,
            batch_limit=payload.batch_limit,
            attachments=payload.attachments,
            overrides=payload.provider_overrides,
        )
        return campaign.to_dict()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/campaigns/{campaign_id}")
async def get_campaign(campaign_id: str) -> dict[str, Any]:
    campaign = campaign_store.get(campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    return campaign.to_dict()


@app.post("/api/campaigns/{campaign_id}/cancel")
async def cancel_campaign(campaign_id: str) -> dict[str, Any]:
    campaign = campaign_store.cancel_campaign(campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    return campaign.to_dict()


@app.get("/api/campaigns/{campaign_id}/report")
async def download_campaign_report(campaign_id: str) -> PlainTextResponse:
    campaign = campaign_store.get(campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    return PlainTextResponse(
        content=campaign.to_report_csv(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{campaign.id}_report.csv"'},
    )


@app.get("/api/campaigns/{campaign_id}/remaining-csv")
async def download_remaining_leads_csv(campaign_id: str) -> PlainTextResponse:
    campaign = campaign_store.get(campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    return PlainTextResponse(
        content=campaign.to_remaining_csv(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{campaign.id}_remaining.csv"'},
    )
