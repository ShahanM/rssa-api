"""Schemas for study components."""

import uuid
from datetime import datetime
from typing import ClassVar, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from .base_schemas import (
    AuditMixin,
    BaseOrderedMixin,
    DBMixin,
    DisplayInfoMixin,
    DisplayNameMixin,
    EmptyStringToNoneMixin,
)
from .survey_components import (
    SurveyConstructPreview,
    SurveyConstructRead,
    SurveyItemRead,
    SurveyScaleLevelRead,
    SurveyScaleRead,
)


class ConditionCountSchema(BaseModel):
    """Schema for condition counts."""

    study_condition_id: uuid.UUID
    study_condition_name: str
    participant_count: int


T = TypeVar('T', bound=BaseModel)


class NavigationWrapper(BaseModel, Generic[T]):
    """Wrap any schema T with navigation fields."""

    """Wrap any schema T with a navigation fields."""

    data: T

    next_id: uuid.UUID | None = None
    next_path: str | None = None


class StudyComponentBase(BaseModel):
    """Base schema for study component."""

    name: str
    description: str


class StudyParentMixin(BaseModel):
    """Mixin for study parent."""

    study_id: uuid.UUID


class StudyComponentCheck(DBMixin, StudyParentMixin):
    """Helper schema to authenticate study access."""


class StudyMetaOverrideMixin(BaseModel):
    """Mixin for study metadata overrides."""

    title: str | None = None
    instructions: str | None = None


# ==============================================================================
# Study conditions
# table: study_conditions
# model: StudyCondition
# ==============================================================================
class StudyConditionBase(StudyComponentBase):
    """Base schema for study condition."""

    recommendation_count: int
    recommender_key: str | None = None
    view_link_key: str | None = None


class StudyConditionCreate(StudyConditionBase):
    """Schema for creating a study condition."""

    study_id: uuid.UUID


class StudyConditionPresent(StudyConditionBase, DBMixin):
    short_code: str


class StudyConditionPreview(StudyComponentBase, DBMixin):
    pass


class StudyConditionRead(StudyConditionBase, DBMixin, StudyParentMixin):
    """Schema for reading a study condition."""

    enabled: bool
    short_code: str


class StudyConditionAdminSchema(StudyConditionRead, AuditMixin):
    """Schema for admin study condition."""


# ==============================================================================
# Study attention checks
# table: study_attention_checks
# model: StudyAttentionCheck
# ==============================================================================
class StudyAttentionCheckBase(BaseModel):
    """Base schema for the attention check blueprint."""

    text: str
    assigned_position: int
    study_step_id: uuid.UUID
    study_step_page_id: uuid.UUID
    study_step_page_content_id: uuid.UUID
    survey_scale_id: uuid.UUID
    expected_survey_scale_level_id: uuid.UUID

    @computed_field
    @property
    def order_position(self) -> int:
        return self.assigned_position


class StudyAttentionCheckCreate(StudyAttentionCheckBase):
    """Schema for creating a study attention check."""


class StudyAttentionCheckRead(StudyAttentionCheckBase, DBMixin, DisplayNameMixin):
    """Schema for reading a study attention check.

    Note: This is used internally for validation and hydration.
    When sent to the frontend, it is 'ghosted' into a SurveyItemRead
    via the StudyStepPageContentRead computed property.
    """

    _display_name_source_field: ClassVar[str] = 'text'


class StudyAttentionCheckAudit(StudyAttentionCheckRead, AuditMixin):
    """Schema for auditing an attention check."""


# ==============================================================================
# Page content
# table: page_contents
# model: PageContent
# ==============================================================================
class StudyStepPageContentBase(BaseModel):
    """Base schema for study step page content."""

    survey_construct_id: uuid.UUID
    survey_scale_id: uuid.UUID
    preamble: str | None = None


class StudyStepPageContentUpdate(BaseModel):
    """Schema for updating study step page content."""

    preamble: str | None = None
    survey_construct_id: uuid.UUID | None = None
    survey_scale_id: uuid.UUID | None = None


class StudyStepPageContentPreview(BaseOrderedMixin, DBMixin):
    """Schema for the study step page content which only shows the associated survey construct."""

    survey_construct: SurveyConstructPreview | None = None

    @computed_field
    @property
    def name(self) -> str:
        if self.survey_construct:
            return self.survey_construct.name
        return ''


class StudyStepPageContentRead(StudyStepPageContentBase, DBMixin, BaseOrderedMixin, DisplayNameMixin, DisplayInfoMixin):
    """Schema for reading study step page content."""

    study_step_page_id: uuid.UUID

    _display_name_source_field: ClassVar[str] = 'name'
    _display_info_source_field: ClassVar[str] = 'description'

    survey_construct: SurveyConstructRead | None = None
    survey_scale: SurveyScaleRead | None = None

    study_attention_check: StudyAttentionCheckRead | None = None

    @computed_field
    @property
    def name(self) -> str:
        if self.survey_construct:
            return self.survey_construct.name
        return ''

    @computed_field
    @property
    def description(self) -> str:
        if self.survey_construct:
            return self.survey_construct.description
        return ''

    @computed_field
    @property
    def items(self) -> list[SurveyItemRead | StudyAttentionCheckRead]:
        """Raw DB items only. Ignored by extract_load_strategies because it's a computed field."""
        # item_list: list = []
        item_list: list = list(self.survey_construct.survey_items) if self.survey_construct else []
        # if self.survey_construct:
        # item_list = self.survey_construct.survey_items
        if self.study_attention_check:
            # if self.study_attention_check in self.items:
            # return item_list
            item_list.insert(self.study_attention_check.assigned_position, self.study_attention_check)

        return item_list

    @computed_field
    @property
    def scale_id(self) -> uuid.UUID | None:
        if self.survey_scale:
            return self.survey_scale.id
        return None

    @computed_field
    @property
    def scale_name(self) -> str:
        if self.survey_scale and self.survey_scale.name:
            return self.survey_scale.name
        return ''

    @computed_field
    @property
    def scale_levels(self) -> list[SurveyScaleLevelRead]:
        if self.survey_scale and self.survey_scale.survey_scale_levels:
            return self.survey_scale.survey_scale_levels
        return []


class StudyStepPageContentPresent(StudyStepPageContentRead):
    """Used ONLY for the final FastAPI response."""


class StudyStepPageContentAudit(StudyStepPageContentRead, AuditMixin):
    """Schema for auditing study step page content."""


# ==============================================================================
# StudyStepPages
# table: study_step_pages
# model: StudyStepPages
# ==============================================================================
class StudyStepPageBase(StudyComponentBase):
    """Base schema for study step page."""

    page_type: str | None = None


class StudyStepPageCreate(StudyStepPageBase):
    """Schema for creating study step page."""

    study_id: uuid.UUID
    study_step_id: uuid.UUID


class StudyStepPageRead(
    StudyStepPageBase,
    DBMixin,
    StudyParentMixin,
    BaseOrderedMixin,
    StudyMetaOverrideMixin,
    DisplayNameMixin,
    DisplayInfoMixin,
    Generic[T],
):
    """Schema for reading study step page."""

    _display_name_source_field: ClassVar[str] = 'name'
    _display_info_source_field: ClassVar[str] = 'description'
    study_step_id: uuid.UUID

    study_step_page_contents: list[T] | None = None


class StudyStepPageReadAdmin(StudyStepPageRead[StudyStepPageContentPreview]):
    """Schema for the admin dashboard."""


class StudyStepPagePresent(StudyStepPageRead[StudyStepPageContentPresent]):
    study_step_page_contents: list[StudyStepPageContentPresent] | None = Field(default_factory=list)


class StudyStepPageAudit(StudyStepPageRead, AuditMixin):
    """Schema for auditing study step page."""


# ==============================================================================
# Study steps
# table: study_step
# model: StudyStep
# ==============================================================================
STEP_TYPE_TO_COMPONENT = {
    'survey': 'SurveyStep',
    'overview': 'StudyOverviewStep',
    'task': 'TaskStep',
    'preference-elicitation': 'PreferenceElicitationStep',
    'consent': 'ConsentStep',
    'instruction': 'InstructionStep',
    'demographics': 'DemographicsStep',
    'extras': 'ExtraStep',
    'end': 'CompletionStep',
}


class StudyStepBase(StudyComponentBase):
    """Base schema for study step."""

    step_type: str | None = None
    path: str


class StudyStepCreate(StudyStepBase):
    """Schema for creating study step."""

    study_id: uuid.UUID


class StudyStepPreview(StudyStepBase, DBMixin, BaseOrderedMixin, DisplayNameMixin, DisplayInfoMixin):
    study_id: uuid.UUID


class StudyStepConfigRead(DBMixin):
    step_type: str | None = None
    path: str

    @computed_field
    @property
    def component_type(self) -> str:
        if self.step_type:
            return STEP_TYPE_TO_COMPONENT[self.step_type]
        return STEP_TYPE_TO_COMPONENT['extras']

    @computed_field
    @property
    def step_id(self) -> uuid.UUID:
        return self.id


class StudyStepRead(
    StudyStepBase,
    DBMixin,
    StudyParentMixin,
    BaseOrderedMixin,
    StudyMetaOverrideMixin,
    DisplayNameMixin,
    DisplayInfoMixin,
):
    """Schema for reading study step."""

    _display_name_source_field: ClassVar[str] = 'name'
    _display_info_source_field: ClassVar[str] = 'description'

    survey_api_root: str | None = None  # Deprecated, use root_page_info instead
    root_page_info: NavigationWrapper[StudyStepPageRead] | None = None


class StudyStepPresent(
    StudyStepBase,
    DBMixin,
    StudyParentMixin,
    BaseOrderedMixin,
    StudyMetaOverrideMixin,
    DisplayNameMixin,
    DisplayInfoMixin,
):
    """Schema for reading study step."""

    _display_name_source_field: ClassVar[str] = 'name'
    _display_info_source_field: ClassVar[str] = 'description'

    survey_api_root: str | None = None  # Deprecated, use root_page_info instead
    root_page_info: NavigationWrapper[StudyStepPagePresent] | None = None


class StudyStepAudit(StudyStepBase, AuditMixin):
    """Schema for auditing study step."""


# ==============================================================================
# Studies
# table: studies
# model: Study
# ==============================================================================
class StudyBase(StudyComponentBase):
    """Base schema for study."""


class StudyCreate(StudyBase):
    """Schema for creating study."""


class StudyRead(StudyBase, DBMixin, DisplayNameMixin, DisplayInfoMixin):
    """Schema for reading study."""

    _display_name_source_field: ClassVar[str] = 'name'
    _display_info_source_field: ClassVar[str] = 'description'

    completion_code: str | None = None
    redirect_url: str | None = None
    dataset_subset: str | None = None


class StudyAudit(StudyRead, AuditMixin):
    """Schema for auditing study."""

    owner_id: uuid.UUID | None = Field(
        None,  # Default value for an optional field
        description="""The owner's transformed identifier, used for querying
		the OAuth provider's API.""",
    )

    total_participants: int | None = None
    participants_by_condition: list[ConditionCountSchema] | None = None


# ==============================================================================
# Api keys
# table: api_keys
# model: ApiKey
# ==============================================================================
class ApiKeyBase(BaseModel):
    """Base schema for API key."""

    description: str


class ApiKeyCreate(ApiKeyBase):
    """Schema for creating API key."""

    study_id: uuid.UUID
    user_id: uuid.UUID


class ApiKeyRead(ApiKeyBase, DBMixin, DisplayNameMixin, DisplayInfoMixin):
    """Schema for reading API key."""

    _display_name_source_field: ClassVar[str] = 'plain_text_key'
    _display_info_source_field: ClassVar[str] = 'description'

    plain_text_key: str

    study_id: uuid.UUID
    user_id: uuid.UUID
    is_active: bool

    created_at: datetime
    last_used_at: datetime | None = None

    @computed_field
    @property
    def updated_at(self) -> datetime | None:
        """Return the last used at timestamp."""
        return self.last_used_at


# ==============================================================================
# Study Authorizations
# table: study_authorizations
# model: StudyAuthorization
# ==============================================================================
class StudyAuthorizationBase(BaseModel):
    """Base schema for study authorization."""

    user_id: uuid.UUID
    role: str = 'viewer'


class StudyAuthorizationCreate(StudyAuthorizationBase):
    """Schema for creating study authorization."""


class StudyAuthorizationRead(StudyAuthorizationBase, DBMixin, AuditMixin):
    """Schema for reading study authorization."""

    study_id: uuid.UUID


class ShufflingMovieQuerySchema(DBMixin):
    imdb_rate_count: int | None
    imdb_avg_rating: float | None

    movielens_rate_count: int
    movielens_avg_rating: float

    @computed_field
    @property
    def rate_count(self) -> int:
        if self.imdb_rate_count:
            return int(self.imdb_rate_count)
        return self.movielens_rate_count

    @computed_field
    def avg_rating(self) -> float:
        if self.imdb_avg_rating:
            return float(self.imdb_avg_rating)
        return self.movielens_avg_rating


class ShuffledMovieListCreate(EmptyStringToNoneMixin):
    """Payload for generating a new pre-shuffled subset of movies."""

    subset_desc: str
    seeds: list[int] = [144]

    strategy: Literal[
        'A-Res',
        'Stratified Chunking RC',
        'Stratified Chunking AvgRatingLD',
        'Stratified Chunking AvgRatingBA',
        'Stratified Tier Sampling',
        'Random',
    ] = 'A-Res'

    year_min: int | None = None
    year_max: int | None = None
    genre: str | None = None
    min_rate_count: int = 50

    exclude_no_emotions: bool = False
    exclude_no_recommendations: bool = False

    page_size: int | None = None
    temporal_discounting: bool | None = None
    base_year: int | None = None
    decay_rate: float | None = None
    include_genre_in_stratification: bool | None = None
    popular_threshold: float | None = None
    popular_per_page: float | None = None
    popular_growth_rate: float | None = None
    initial_popular_schedue: list[int] | None = None
    genre_bucket_size: int | None = None
    genre_repr_per_page: float | None = None
    active_anchor_limit: int | None = None

    tier_sample_sizes: list[int] | None = Field(default=None)
    tier_cutoffs: list[float] | None = Field(default=None)

    @model_validator(mode='after')
    def validate_tier_sampling(self) -> 'ShuffledMovieListCreate':
        if self.strategy != 'Stratified Tier Sampling':
            self.tier_sample_sized = None
            self.tier_cutoffs = None
            return self

        if not self.tier_sample_sizes or any(n < 1 for n in self.tier_sample_sizes):
            raise ValueError('tier_sample_sizes must be a non-empty list of positive integers.')

        if self.tier_cutoffs:
            expected_cutoffs = len(self.tier_sample_sizes) - 1
            if len(self.tier_cutoffs) != expected_cutoffs:
                raise ValueError(
                    f'Expected {expected_cutoffs} tier_cutoffs for {len(self.tier_sample_sizes)} tiers, '
                    f'got {len(self.tier_cutoffs)}.'
                )
            if not all(0.0 < c < 1.0 for c in self.tier_cutoffs) or self.tier_cutoffs != sorted(set(self.tier_cutoffs)):
                raise ValueError('tier_cutoffs must be strictly increasing floats between 0 and 1.')
        self.page_size = None
        self.temporal_discounting = None
        self.base_year = None
        self.decay_rate = None
        self.include_genre_in_stratification = None
        self.popular_threshold = None
        self.popular_per_page = None
        self.popular_growth_rate = None
        self.initial_popular_schedue = None
        self.genre_bucket_size = None
        self.genre_repr_per_page = None
        self.active_anchor_limit = None

        return self


class ShuffledMovieList(DBMixin):
    """ShhuffledMovieList schema."""

    subset_desc: str
    seed: int


class ErrorResponse(BaseModel):
    """Standard error response model."""

    detail: str


class StudyCompletionPayload(BaseModel):
    """Study completion payload."""

    completion_code: str
    redirect_url: str

    model_config = ConfigDict(
        from_attributes=True,
    )


class StudyConfigSchema(BaseModel):
    """Schema for the full study configuration."""

    study_id: uuid.UUID
    steps: list[StudyStepConfigRead]


class StudyDataSubset(DBMixin):
    dataset_subset: str | None = None


class ResumePayloadSchema(BaseModel):
    """Payload for resuming a study session."""

    resume_code: str


class ResumeResponseSchema(BaseModel):
    """Response schema for a resumed session."""

    current_step_id: uuid.UUID
    current_page_id: uuid.UUID | None = None
    token: str

    model_config = ConfigDict(from_attributes=True)
