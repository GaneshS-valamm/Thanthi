"""Brevo sender management service helpers exposed via gRPC."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from services.brevo_sender_service import (
    add_domain,
    add_sender_email,
    list_domains,
    list_sender_emails,
    select_sender_emails,
    verify_domain,
)


class SenderManagementServicer:
    def __init__(self, session_factory):
        self._session_factory = session_factory

    async def list_domains(self):
        async with self._session_factory() as session:
            return await list_domains(session)

    async def list_sender_emails(self, domain_name: str):
        async with self._session_factory() as session:
            return await list_sender_emails(session, domain_name)

    async def add_domain(self, domain_name: str):
        async with self._session_factory() as session:
            return await add_domain(session, domain_name)

    async def verify_domain(self, domain_name: str):
        async with self._session_factory() as session:
            return await verify_domain(session, domain_name)

    async def add_sender_email(self, domain_name: str, email: str, name: str | None = None):
        async with self._session_factory() as session:
            return await add_sender_email(session, domain_name, email, name)

    async def select_sender_emails(self, campaign_id: str, sender_ids: list[str]):
        async with self._session_factory() as session:
            return await select_sender_emails(session, campaign_id, sender_ids)
