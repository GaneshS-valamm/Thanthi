"""gRPC campaign servicer placeholder that reuses the REST business logic layer."""

from __future__ import annotations


class CampaignServicer:
    def __init__(self, session_factory):
        self._session_factory = session_factory
