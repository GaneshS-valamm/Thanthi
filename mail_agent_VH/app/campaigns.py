"""Async campaign manager with live progress tracking, cancellation, and CSV reporting."""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import BASE_DIR, settings
from app.mailer import EmailAttachment, MailSession, ProviderOverrides, ResolvedMailConfig, validate_attachments
from app.templating import render_email

logger = logging.getLogger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class RecipientResult:
    row_index: int
    email: str
    firstname: str
    data: dict[str, str]
    note: str = ""
    status: str = "pending"  # pending | sent | failed | skipped
    error: str | None = None
    sent_at: str | None = None
    sent_folder_saved: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "row_index": self.row_index,
            "email": self.email,
            "firstname": self.firstname,
            "status": self.status,
            "error": self.error,
            "sent_at": self.sent_at,
            "sent_folder_saved": self.sent_folder_saved,
        }


@dataclass
class Campaign:
    id: str
    from_name: str
    from_email: str
    reply_to: str
    subject_template: str
    html_template: str
    provider: str
    delay_seconds: float
    vary_greeting: bool = True
    warmup_pacing: bool = False
    batch_limit: int | None = None
    attachments: list[EmailAttachment] = field(default_factory=list)
    recipients: list[RecipientResult] = field(default_factory=list)
    status: str = "queued"  # queued | sending | completed | completed_with_errors | failed | cancelled
    created_at: str = field(default_factory=_utc_now_iso)
    completed_at: str | None = None
    fatal_error: str | None = None
    report_file: str | None = None
    cancel_requested: bool = False
    _task: asyncio.Task[None] | None = field(default=None, repr=False)

    def counts(self) -> dict[str, int]:
        total = len(self.recipients)
        sent = sum(1 for r in self.recipients if r.status == "sent")
        failed = sum(1 for r in self.recipients if r.status == "failed")
        skipped = sum(1 for r in self.recipients if r.status == "skipped")
        pending = total - sent - failed - skipped
        return {
            "total": total,
            "sent": sent,
            "failed": failed,
            "skipped": skipped,
            "pending": pending,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "from_name": self.from_name,
            "from_email": self.from_email,
            "reply_to": self.reply_to,
            "subject_template": self.subject_template,
            "provider": self.provider,
            "status": self.status,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "fatal_error": self.fatal_error,
            "report_file": self.report_file,
            "attachments": [{"filename": a.clean_filename(), "content_type": a.content_type} for a in self.attachments],
            "counts": self.counts(),
            "recipients": [r.to_dict() for r in self.recipients],
        }

    def to_report_csv(self) -> str:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["row_index", "firstname", "email", "status", "sent_at", "error"])
        for r in self.recipients:
            writer.writerow([r.row_index, r.firstname, r.email, r.status, r.sent_at or "", r.error or ""])
        return output.getvalue()

    def to_remaining_csv(self) -> str:
        remaining = [r for r in self.recipients if r.status in {"pending", "skipped", "failed"}]
        extra_keys: list[str] = []
        for r in remaining:
            for k in r.data.keys():
                if k.lower() not in {"firstname", "email", "note", "notes"} and k not in extra_keys:
                    extra_keys.append(k)

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["firstname", "email", "note", *extra_keys])
        for r in remaining:
            writer.writerow([r.firstname, r.email, r.note, *[r.data.get(k, "") for k in extra_keys]])
        return output.getvalue()


class CampaignStore:
    def __init__(self, max_history: int = 25, reports_dir: Path | None = None) -> None:
        self._campaigns: dict[str, Campaign] = {}
        self._max_history = max_history
        self.reports_dir = reports_dir or (BASE_DIR / "reports")

    def _persist_report(self, campaign: Campaign) -> None:
        try:
            self.reports_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            report_path = self.reports_dir / f"{stamp}_{campaign.id}_report.csv"
            report_path.write_text(campaign.to_report_csv(), encoding="utf-8")
            campaign.report_file = str(report_path)
        except Exception as exc:
            logger.warning("Failed to persist local CSV report for %s: %s", campaign.id, exc)

    def get(self, campaign_id: str) -> Campaign | None:
        return self._campaigns.get(campaign_id)

    def list_recent(self) -> list[dict[str, Any]]:
        return [c.to_dict() for c in reversed(list(self._campaigns.values()))]

    async def start_campaign(
        self,
        *,
        from_name: str,
        from_email: str,
        reply_to: str,
        subject_template: str,
        html_template: str,
        recipients_payload: list[dict[str, Any]],
        delay_seconds: float | None = None,
        vary_greeting: bool = True,
        warmup_pacing: bool = False,
        batch_limit: int | None = None,
        attachments: list[EmailAttachment] | None = None,
        overrides: ProviderOverrides | None = None,
    ) -> Campaign:
        if not recipients_payload:
            raise ValueError("No recipients provided.")
        if len(recipients_payload) > settings.max_recipients_per_campaign:
            raise ValueError(
                f"Campaign exceeds maximum allowed recipients ({settings.max_recipients_per_campaign})."
            )
        if batch_limit is not None and batch_limit < 1:
            raise ValueError("Warm-up batch limit must be at least 1.")

        validated_attachments = validate_attachments(attachments)
        resolved_cfg = ResolvedMailConfig.resolve(overrides)
        resolved_cfg.validate_for_sending()

        effective_delay = settings.send_delay_seconds if delay_seconds is None else max(0.0, delay_seconds)
        if warmup_pacing:
            effective_delay = max(effective_delay, 5.0)

        recipient_results: list[RecipientResult] = []
        for idx, item in enumerate(recipients_payload, start=1):
            email = str(item.get("email", "")).strip()
            firstname = str(item.get("firstname", "")).strip()
            note = str(item.get("note", "")).strip()
            data = item.get("data") if isinstance(item.get("data"), dict) else {}
            row_index = int(item.get("row_index", idx))
            recipient_results.append(
                RecipientResult(
                    row_index=row_index,
                    email=email,
                    firstname=firstname,
                    note=note,
                    data={str(k): str(v) for k, v in data.items()},
                )
            )

        campaign = Campaign(
            id=f"camp_{uuid.uuid4().hex[:10]}",
            from_name=from_name.strip(),
            from_email=from_email.strip(),
            reply_to=(reply_to or from_email).strip(),
            subject_template=subject_template,
            html_template=html_template,
            provider=resolved_cfg.provider,
            delay_seconds=effective_delay,
            vary_greeting=vary_greeting,
            warmup_pacing=warmup_pacing,
            batch_limit=batch_limit,
            attachments=validated_attachments,
            recipients=recipient_results,
            status="queued",
        )

        self._campaigns[campaign.id] = campaign
        if len(self._campaigns) > self._max_history:
            oldest_key = next(iter(self._campaigns))
            if oldest_key != campaign.id:
                del self._campaigns[oldest_key]

        campaign._task = asyncio.create_task(self._run_campaign(campaign, resolved_cfg))
        return campaign

    async def _run_campaign(self, campaign: Campaign, cfg: ResolvedMailConfig) -> None:
        campaign.status = "sending"
        sent_in_run = 0
        try:
            async with MailSession(cfg) as session:
                for idx, recipient in enumerate(campaign.recipients):
                    if campaign.cancel_requested:
                        recipient.status = "skipped"
                        continue

                    if campaign.batch_limit is not None and sent_in_run >= campaign.batch_limit:
                        recipient.status = "skipped"
                        recipient.error = f"Deferred (warm-up batch limit: {campaign.batch_limit})"
                        continue

                    if not recipient.email:
                        recipient.status = "failed"
                        recipient.error = "Missing email address"
                        continue

                    rendered = render_email(
                        campaign.subject_template,
                        campaign.html_template,
                        {
                            "row_index": recipient.row_index,
                            "email": recipient.email,
                            "firstname": recipient.firstname,
                            "note": recipient.note,
                            "data": recipient.data,
                        },
                        vary_greeting=campaign.vary_greeting,
                    )
                    try:
                        send_res = await session.send(
                            from_name=campaign.from_name,
                            from_email=campaign.from_email,
                            to_email=recipient.email,
                            subject=rendered["subject"],
                            html_body=rendered["html"],
                            text_body=rendered["text"],
                            reply_to=campaign.reply_to,
                            attachments=campaign.attachments,
                        )
                        recipient.status = "sent"
                        recipient.sent_at = _utc_now_iso()
                        if isinstance(send_res, dict) and "saved_to_sent" in send_res:
                            recipient.sent_folder_saved = bool(send_res["saved_to_sent"])
                        sent_in_run += 1
                    except Exception as exc:
                        recipient.status = "failed"
                        recipient.error = str(exc)

                    has_more = idx < len(campaign.recipients) - 1 and (
                        campaign.batch_limit is None or sent_in_run < campaign.batch_limit
                    )
                    if campaign.delay_seconds > 0 and has_more and not campaign.cancel_requested:
                        if campaign.warmup_pacing:
                            # Organic human-like warm-up pacing + breathing pause every 10 emails
                            jittered = campaign.delay_seconds * random.uniform(0.8, 1.45)
                            if sent_in_run > 0 and sent_in_run % 10 == 0:
                                jittered += 15.0
                        else:
                            # Add slight organic jitter (±25%) to avoid robotic fixed-interval bursts
                            jittered = campaign.delay_seconds * random.uniform(0.75, 1.25)
                        await asyncio.sleep(jittered)

            if campaign.cancel_requested:
                for r in campaign.recipients:
                    if r.status == "pending":
                        r.status = "skipped"
                campaign.status = "cancelled"
            else:
                counts = campaign.counts()
                campaign.status = "completed_with_errors" if counts["failed"] > 0 else "completed"
        except Exception as exc:
            campaign.fatal_error = str(exc)
            campaign.status = "failed"
            for r in campaign.recipients:
                if r.status == "pending":
                    r.status = "failed"
                    r.error = campaign.fatal_error
        finally:
            campaign.completed_at = _utc_now_iso()
            self._persist_report(campaign)

    def cancel_campaign(self, campaign_id: str) -> Campaign | None:
        campaign = self.get(campaign_id)
        if campaign is None:
            return None
        if campaign.status in {"queued", "sending"}:
            campaign.cancel_requested = True
        return campaign


campaign_store = CampaignStore()
