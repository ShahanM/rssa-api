import json
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field

from rssa_api.data.utility import generate_code_from_uuid


class ExportBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class IdMixin(ExportBase):
    id: uuid.UUID


class ExportStudyComponentBase(ExportBase):
    name: str


class ExportSurveyItem(ExportBase):
    text: str
    is_negative: bool


class ExportSurveyScaleLevel(ExportBase):
    label: str
    value: int


class StudyAttentionCheckMinimalRead(ExportBase):
    expected_survey_scale_level_id: uuid.UUID


class ExportParticipantAttentionCheckResponse(ExportBase):
    responded_survey_scale_level_id: uuid.UUID | None = Field(exclude=True, repr=False)
    study_attention_check: StudyAttentionCheckMinimalRead = Field(exclude=True, repr=False)

    @computed_field
    def passed_attention(self) -> bool:
        if not self.responded_survey_scale_level_id:
            return False
        return self.responded_survey_scale_level_id == self.study_attention_check.expected_survey_scale_level_id


class ExportParticipantSurveyResponse(ExportBase):
    """Triggers joinedload() for the 1-to-1 context lookups."""

    study_step: ExportStudyComponentBase
    survey_construct: ExportStudyComponentBase
    survey_item: ExportSurveyItem | None = None
    survey_scale_level: ExportSurveyScaleLevel | None = None


class DynamicPayload(BaseModel):
    """Schema for dynamic payload with extra fields."""

    experiment_condition: str | None = None
    extra: dict[str, Any] = {}

    model_config = {'extra': 'allow'}


class ExportParticipantStudyInteraction(ExportBase):
    context_tag: str = Field(exclude=True, repr=False)
    created_at: datetime = Field(exclude=True, repr=False)
    payload_json: dict[str, Any]


class ExportParticipantFeedback(ExportBase):
    response_text: str


class ExportParticipantDemographic(ExportBase):
    age_range: str | None = None
    gender: str | None = None
    gender_other: str | None = None
    race: str | None = None
    race_other: str | None = None
    education: str | None = None
    country: str | None = None
    state_region: str | None = None
    urbanicity: str | None = None


class ParticipantExportBase(ExportBase):
    """The root schema for all the participant data exports."""

    id: uuid.UUID
    current_status: str
    study_condition: ExportStudyComponentBase
    is_flagged: bool


class ParticipantSurveyResponseSchema(ParticipantExportBase):
    survey_responses: list[ExportParticipantSurveyResponse] = Field(default_factory=list)
    attention_check_responses: list[ExportParticipantAttentionCheckResponse] = Field(default_factory=list)


class ParticipantExplicitInteractionsSchema(ParticipantExportBase):
    activity_responses: list[ExportParticipantStudyInteraction] = Field(default_factory=list)


class ParticipantFeedbackSchema(ParticipantExportBase):
    freeform_responses: list[ExportParticipantFeedback]


class ParticipantDemographicSchema(ParticipantExportBase):
    demographics: list[ExportParticipantDemographic]


def _build_base_acronym(construct_name: str) -> str:
    """Extracts the base acronym, stopping at the first non-alpha word."""
    words = construct_name.split()
    acronym_chars = []

    for word in words:
        if not word:
            continue
        if not word[0].isalpha():
            break
        acronym_chars.append(word[0].upper())

    return ''.join(acronym_chars) or 'Q'


def _get_or_create_shortcode(
    full_header: str,
    construct_name: str,
    header_mapping: dict[str, str],
    construct_registry: dict[str, str],
    used_acronyms: set[str],
    item_counters: dict[str, int],
) -> str:
    """Fetches existing shortcode or generates a new one, handling collisions."""
    if full_header in header_mapping:
        return header_mapping[full_header]

    if construct_name not in construct_registry:
        base_acronym = _build_base_acronym(construct_name)
        candidate = base_acronym
        counter = 1

        while candidate in used_acronyms:
            counter += 1
            candidate = f'{base_acronym}{counter}'

        construct_registry[construct_name] = candidate
        used_acronyms.add(candidate)
        item_counters[construct_name] = 0

    item_counters[construct_name] += 1
    shortcode = f'{construct_registry[construct_name]}_{item_counters[construct_name]}'

    header_mapping[full_header] = shortcode
    return shortcode


def _get_flat_row_meta(p: ParticipantExportBase):
    return {
        'Participant_ID': generate_code_from_uuid(p.id),
        'Status': p.current_status,
        'Condition': p.study_condition.name if p.study_condition else 'None',
        'Flagged': p.is_flagged,
    }


def flatten_participant_for_csv(
    p: ParticipantSurveyResponseSchema,
    header_mapping: dict[str, str],
    construct_registry: dict[str, str],
    used_acronyms: set[str],
    item_counters: dict[str, int],
) -> dict[str, str]:
    """Pivots participant survey data into a flat CSV row format."""
    flat_row = _get_flat_row_meta(p)

    for resp in p.survey_responses:
        step_name = resp.study_step.name
        construct_name = resp.survey_construct.name

        item_text = resp.survey_item.text if resp.survey_item else 'General'
        is_neg = resp.survey_item.is_negative if resp.survey_item else False

        full_header = f'{step_name} | {construct_name} - {item_text}'

        short_col_header = _get_or_create_shortcode(
            full_header, construct_name, header_mapping, construct_registry, used_acronyms, item_counters
        )

        short_col_header_label = f'{short_col_header}_wlabel'
        answer = ''
        value = 0

        if resp.survey_scale_level:
            value = resp.survey_scale_level.value * -1 if is_neg else resp.survey_scale_level.value
            answer = f'{resp.survey_scale_level.value} - {resp.survey_scale_level.label}'

        flat_row[short_col_header_label] = answer
        flat_row[short_col_header] = str(value)

    for i, resp in enumerate(p.attention_check_responses, 1):
        col_header_label = f'attention_check_{i}'
        short_header_label = f'achk_{i}'
        header_mapping[col_header_label] = short_header_label
        flat_row[short_header_label] = str(resp.passed_attention)

    return flat_row


def _aggegrate_interactions(interactions_data: list[ExportParticipantStudyInteraction]) -> dict[str, list]:
    aggregated: dict[str, list] = defaultdict(list)

    def _collect(data: dict) -> None:
        for key, value in data.items():
            if key == 'extra' or value is None:
                continue
            if isinstance(value, list):
                aggregated[key].extend(value)
            else:
                aggregated[key].append(value)

    for interaction in interactions_data:
        payload = interaction.payload_json or {}
        extra = payload.get('extra')

        # Collect from extra and top-level without overwriting either
        if isinstance(extra, dict):
            _collect(extra)
        _collect(payload)

    return aggregated


def flatten_participant_interactions(p: ParticipantExplicitInteractionsSchema) -> dict[str, str]:
    """Aggregates all top-level and extra interaction fields into fixed columns."""
    flat_row = _get_flat_row_meta(p)
    sorted_interactions = sorted(p.activity_responses, key=lambda x: x.created_at)

    aggregated = _aggegrate_interactions(sorted_interactions)

    for key, values in aggregated.items():
        if not values:
            continue

        # Sort any list of timestamped objects
        if all(isinstance(v, dict) and 'timestamp' in v for v in values):
            values.sort(key=lambda x: x['timestamp'])

        # Keep single scalar values (like experiment_condition) as plain strings;
        # serialize everything else as valid JSON
        if len(values) == 1 and not isinstance(values[0], (dict, list)):
            flat_row[key] = str(values[0])
        else:
            flat_row[key] = json.dumps(values)

    return flat_row


def flatten_participant_feedback(p: ParticipantFeedbackSchema) -> dict[str, str]:
    """Pivots participant feedback data into a flat row format."""
    flat_row = _get_flat_row_meta(p)

    for i, response in enumerate(p.freeform_responses):
        col_name = f'feedback_{i}'
        flat_row[col_name] = response.response_text or ''

    return flat_row


def flatten_participant_demographic(p: ParticipantDemographicSchema) -> dict[str, str]:
    """Pivots participant demographic data into a flat row format."""
    flat_row = _get_flat_row_meta(p)

    # This is an accidental db design where the model is stored as a 1-to-many instead of a 1-to-1
    flat_row.update(p.demographics[0].model_dump())

    return flat_row


class ParticipantTelemetrySchema(BaseModel):
    participant_id: uuid.UUID
    session_id: uuid.UUID
    study_id: uuid.UUID

    event_type: str
    item_id: uuid.UUID | None = None
    event_data: dict[str, Any]

    client_timestamp: datetime = Field(exclude=True, repr=False)
    server_timestamp: datetime = Field(repr=False)

    model_config = ConfigDict(from_attributes=True)


def group_telemetry_by_participant(
    events: list[ParticipantTelemetrySchema],
) -> list[dict[str, Any]]:
    """Groups telemetry events under anonymized participant IDs, sorted chronologically."""
    grouped: dict[str, list[ParticipantTelemetrySchema]] = defaultdict(list)

    for event in events:
        p_code = generate_code_from_uuid(event.participant_id)
        grouped[p_code].append(event)

    result = []
    for p_code, p_events in grouped.items():
        # Access server_timestamp directly since Field(exclude=True) only affects model_dump()
        p_events.sort(key=lambda e: e.server_timestamp)

        history = [
            {
                'Session_ID': generate_code_from_uuid(e.session_id),
                'Event_Type': e.event_type,
                'Item_ID': generate_code_from_uuid(e.item_id) if e.item_id else None,
                'Event_Data': e.event_data,
            }
            for e in p_events
        ]

        result.append(
            {
                'Participant_ID': p_code,
                'History': history,
            }
        )

    return result
