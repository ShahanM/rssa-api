"""Router for exporting study data from the study dashboard."""

import csv
import io
import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from rssa_storage.shared import RepoQueryOptions
from starlette.responses import StreamingResponse

from rssa_api.data.schemas.export_schemas import (
    ExportStudyComponentBase,
    IdMixin,
    ParticipantDemographicSchema,
    ParticipantExplicitInteractionsSchema,
    ParticipantFeedbackSchema,
    ParticipantSurveyResponseSchema,
    ParticipantTelemetrySchema,
    flatten_participant_demographic,
    flatten_participant_feedback,
    flatten_participant_for_csv,
    flatten_participant_interactions,
    group_telemetry_by_participant,
)
from rssa_api.data.services.dependencies import StudyServiceDep
from rssa_api.data.services.study_components import StudyParticipantServiceDep
from rssa_api.data.services.telemetry_service import TelemetryServiceDep
from rssa_api.data.utility import generate_code_from_uuid

BASE_EXPORT_HEADER = ['Participant_ID', 'Status', 'Condition', 'Flagged']
TELEMETRY_HEADER = [
    'Study_ID',
    'Participant_ID',
    'Session_ID',
    'Server_Timestamp',
    'Event_Type',
    'Item_ID',
    'Event_Data',
]


router = APIRouter(prefix='/export')


def _iter_csv(
    fieldnames: list[str],
    data_rows: list[dict[str, Any]],
    *,
    label_row: dict[str, Any] | None = None,
    delimiter: str = ',',
):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames, delimiter=delimiter)

    writer.writeheader()
    yield output.getvalue()
    output.seek(0)
    output.truncate(0)

    if label_row:
        writer.writerow(label_row)
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)

    for row in data_rows:
        writer.writerow({col: row.get(col, '') for col in fieldnames})
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)


@router.get('/demographics/')
async def export_demographic_data(
    study_id: uuid.UUID,
    participant_service: StudyParticipantServiceDep,
    study_service: StudyServiceDep,
):
    study = await study_service.get(study_id, ExportStudyComponentBase)
    options = RepoQueryOptions(filters={'current_status': 'completed', 'discarded': False, 'is_verified': True})
    participants: list[ParticipantDemographicSchema] = await participant_service.get_all(
        schema=ParticipantDemographicSchema,
        owner_id=study_id,
        options=options,
    )

    if not participants:
        raise HTTPException(status_code=404, detail='No data found for this study.')

    flat_data = [flatten_participant_demographic(p) for p in participants]
    dynamic_headers = set()

    for row in flat_data:
        for key in row.keys():
            if key not in BASE_EXPORT_HEADER:
                dynamic_headers.add(key)

    final_fieldnames = BASE_EXPORT_HEADER + sorted(dynamic_headers)

    study_name = study.name.replace(' ', '_') if study else generate_code_from_uuid(study_id, 4)
    return StreamingResponse(
        _iter_csv(final_fieldnames, flat_data, delimiter='\t'),
        media_type='text/tab-separated-values',
        headers={'Content-Disposition': f'attachment; filename=study_{study_name}_demographics.tsv'},
    )


@router.get('/survey/')
async def export_study_data(
    study_id: uuid.UUID,
    participant_service: StudyParticipantServiceDep,
    study_service: StudyServiceDep,
):
    study = await study_service.get(study_id, ExportStudyComponentBase)
    options = RepoQueryOptions(filters={'current_status': 'completed', 'discarded': False, 'is_verified': True})
    participants: list[ParticipantSurveyResponseSchema] = await participant_service.get_all(
        schema=ParticipantSurveyResponseSchema,
        owner_id=study_id,
        options=options,
    )

    if not participants:
        raise HTTPException(status_code=404, detail='No data found for this study.')

    header_mapping: dict[str, str] = {}

    construct_registry: dict[str, str] = {}
    used_acronyms: set[str] = set()
    item_counters: dict[str, int] = {}
    flat_data = [
        flatten_participant_for_csv(p, header_mapping, construct_registry, used_acronyms, item_counters)
        for p in participants
    ]
    final_fieldnames = BASE_EXPORT_HEADER + list(header_mapping.values())

    for short_code in header_mapping.values():
        if not short_code.startswith('achk_'):
            final_fieldnames.append(f'{short_code}_wlabel')
        final_fieldnames.append(short_code)

    label_row = {
        'Participant_ID': 'De-identified Hash',
        'Status': 'Participant Status',
        'Condition': 'Assigned Study Condition',
        'Flagged': 'Participant data is questionable',
    }
    for full_text, short_code in header_mapping.items():
        if short_code.startswith('achk_'):
            label_row[short_code] = full_text
        else:
            label_row[f'{short_code}_wlabel'] = f'{full_text} (Text)'
            label_row[short_code] = f'{full_text} (Value)'

    study_name = generate_code_from_uuid(study_id, 4)
    if study:
        study_name = study.name.replace(' ', '_')
    return StreamingResponse(
        # iter_csv(),
        _iter_csv(final_fieldnames, flat_data, label_row=label_row),
        media_type='text/csv',
        headers={'Content-Disposition': f'attachment; filename=study_{study_name}_export.csv'},
    )


@router.get('/exp-interacts/')
async def export_explicit_interactions(
    study_id: uuid.UUID,
    participant_service: StudyParticipantServiceDep,
    study_service: StudyServiceDep,
):
    study = await study_service.get(study_id, ExportStudyComponentBase)
    options = RepoQueryOptions(filters={'current_status': 'completed', 'discarded': False, 'is_verified': True})
    participants: list[ParticipantExplicitInteractionsSchema] = await participant_service.get_all(
        schema=ParticipantExplicitInteractionsSchema,
        owner_id=study_id,
        options=options,
    )

    if not participants:
        raise HTTPException(status_code=404, detail='No data found for this study.')

    flat_data = [flatten_participant_interactions(p) for p in participants]
    dynamic_headers = set()

    for row in flat_data:
        for key in row.keys():
            if key not in BASE_EXPORT_HEADER:
                dynamic_headers.add(key)

    final_fieldnames = BASE_EXPORT_HEADER + sorted(dynamic_headers)

    study_name = study.name.replace(' ', '_') if study else generate_code_from_uuid(study_id, 4)
    return StreamingResponse(
        _iter_csv(final_fieldnames, flat_data, delimiter='\t'),
        media_type='text/tab-separated-values',
        headers={'Content-Disposition': f'attachment; filename=study_{study_name}_interactions.tsv'},
    )


@router.get('/feedback/')
async def export_feedback(
    study_id: uuid.UUID,
    participant_service: StudyParticipantServiceDep,
    study_service: StudyServiceDep,
):
    study = await study_service.get(study_id, ExportStudyComponentBase)
    options = RepoQueryOptions(filters={'current_status': 'completed', 'discarded': False, 'is_verified': True})
    participants: list[ParticipantFeedbackSchema] = await participant_service.get_all(
        schema=ParticipantFeedbackSchema,
        owner_id=study_id,
        options=options,
    )

    if not participants:
        raise HTTPException(status_code=404, detail='No data found for this study.')

    flat_data = [flatten_participant_feedback(p) for p in participants]
    dynamic_headers = set()

    for row in flat_data:
        for key in row.keys():
            if key not in BASE_EXPORT_HEADER:
                dynamic_headers.add(key)

    sorted_feedback_headers = sorted(dynamic_headers, key=lambda x: int(x.split('_')[1]))
    final_fieldnames = BASE_EXPORT_HEADER + sorted_feedback_headers

    study_name = study.name.replace(' ', '_') if study else generate_code_from_uuid(study_id, 4)
    return StreamingResponse(
        _iter_csv(final_fieldnames, flat_data, delimiter='\t'),
        media_type='text/tab-separated-values',
        headers={'Content-Disposition': f'attachment; filename=study_{study_name}_feedback.tsv'},
    )


async def _get_valid_study_telemetry(
    study_id: uuid.UUID,
    participant_service: StudyParticipantServiceDep,
    telemetry_service: TelemetryServiceDep,
    study_service: StudyServiceDep,
) -> tuple[str, list[ParticipantTelemetrySchema]]:
    study = await study_service.get(study_id, ExportStudyComponentBase)
    study_name = study.name.replace(' ', '_') if study else generate_code_from_uuid(study_id, 4)

    p_options = RepoQueryOptions(filters={'current_status': 'completed', 'discarded': False, 'is_verified': True})
    participants = await participant_service.get_all(
        schema=IdMixin,
        owner_id=study_id,
        options=p_options,
    )
    if not participants:
        raise HTTPException(status_code=404, detail='No valid participants found for this study.')

    valid_ids = [p.id for p in participants]

    t_options = RepoQueryOptions(
        filters={'study_id': study_id, 'participant_id': valid_ids}  # adjust filter key if your repo uses __in
    )
    events: list[ParticipantTelemetrySchema] = await telemetry_service.get_all(
        schema=ParticipantTelemetrySchema,
        options=t_options,
    )
    if not events:
        raise HTTPException(status_code=404, detail='No telemetry data found for this study.')

    return study_name, events


def flatten_telemetry_long(events: list[ParticipantTelemetrySchema]) -> list[dict[str, str]]:
    sorted_events = sorted(events, key=lambda e: (e.participant_id, e.server_timestamp))
    return [
        {
            'Study_ID': generate_code_from_uuid(e.study_id),
            'Participant_ID': generate_code_from_uuid(e.participant_id),
            'Session_ID': generate_code_from_uuid(e.session_id),
            'Server_Timestamp': e.server_timestamp.isoformat(),
            'Event_Type': e.event_type,
            'Item_ID': str(e.item_id) if e.item_id else '',
            'Event_Data': json.dumps(e.event_data),
        }
        for e in sorted_events
    ]


@router.get('/telemetry/tsv')
async def export_telemetry_tsv(
    study_id: uuid.UUID,
    participant_service: StudyParticipantServiceDep,
    telemetry_service: TelemetryServiceDep,
    study_service: StudyServiceDep,
):
    study_name, events = await _get_valid_study_telemetry(
        study_id, participant_service, telemetry_service, study_service
    )
    flat_rows = flatten_telemetry_long(events)

    return StreamingResponse(
        _iter_csv(TELEMETRY_HEADER, flat_rows, delimiter='\t'),
        media_type='text/tab-separated-values',
        headers={'Content-Disposition': f'attachment; filename=study_{study_name}_telemetry.tsv'},
    )


@router.get('/telemetry/json')
async def export_telemetry_json(
    study_id: uuid.UUID,
    participant_service: StudyParticipantServiceDep,
    telemetry_service: TelemetryServiceDep,
    study_service: StudyServiceDep,
):
    study_name, events = await _get_valid_study_telemetry(
        study_id, participant_service, telemetry_service, study_service
    )
    grouped_data = group_telemetry_by_participant(events)

    return StreamingResponse(
        iter([json.dumps(grouped_data, indent=2)]),
        media_type='application/json',
        headers={'Content-Disposition': f'attachment; filename=study_{study_name}_telemetry.json'},
    )
