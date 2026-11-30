"""Telemetry service."""

import uuid
from typing import Annotated

from fastapi import Depends
from rssa_storage.telemetrydb.models import ParticipantTelemetry
from rssa_storage.telemetrydb.repositories import TelemetryRepo

from rssa_api.data.schemas.telemetry import TelemetryBatchPayload
from rssa_api.data.services.base_service import BaseService
from rssa_api.data.sources.telemetrydb import get_repository, get_service


class TelemetryService(BaseService[ParticipantTelemetry, TelemetryRepo]):
    """Service to help record implicit behavior data."""

    def __init__(self, repository: TelemetryRepo):
        """Initialization code! Why do I need to document this?"""
        self.repo = repository

    async def process_batch(
        self, participant_id: uuid.UUID, session_id: uuid.UUID, study_id: uuid.UUID, payload: TelemetryBatchPayload
    ) -> None:
        """Transforms the batch payload into models and executes a bulk insert."""
        instances = [
            ParticipantTelemetry(
                participant_id=participant_id,
                session_id=session_id,
                study_id=study_id,
                event_type=event.event_type,
                item_id=event.item_id,
                event_data=event.event_data,
                client_timestamp=event.client_timestamp,
            )
            for event in payload.events
        ]

        await self.repo.create_all(instances)


TelemetryServiceDep = Annotated[
    TelemetryService,
    Depends(get_service(TelemetryService, get_repository(TelemetryRepo))),
]
