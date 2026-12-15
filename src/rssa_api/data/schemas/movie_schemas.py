"""Movie related schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, computed_field, model_validator

from rssa_api.data.schemas.base_schemas import DBMixin


class EmotionsSchema(DBMixin):
    """Schema for movie emotions."""

    movie_id: uuid.UUID
    movielens_id: str
    anger: float
    anticipation: float
    disgust: float
    fear: float
    joy: float
    surprise: float
    sadness: float
    trust: float


class RecommendationTextSchema(DBMixin):
    """Schema for recommendation text associated with a movie."""

    movie_id: uuid.UUID
    formal: str
    informal: str
    source: str | None
    model: str | None
    created_at: datetime
    updated_at: datetime


class MovieBase(DBMixin):
    title: str
    year: int
    movielens_id: str
    poster: str
    tmdb_poster: str | None = ''


class MovieSchema(DBMixin):
    """Base schema for a Movie."""

    # imdb_id: str | None
    # tmdb_id: str | None
    movielens_id: str

    title: str
    year: int
    # ave_rating: float

    # imdb_avg_rating: float | None
    # imdb_rate_count: int | None

    # tmdb_avg_rating: float | None
    # tmdb_rate_count: int | None

    genre: str
    director: str | None
    cast: str
    description: str
    # poster: str
    tmdb_poster: str | None = ''
    # poster_identifier: str | None = ''


class MovieUpdateSchema(BaseModel):
    """Schema for updating a Movie (PATCH). All fields are optional."""

    title: str | None = None
    year: int | None = None
    genre: str | None = None
    director: str | None = None
    cast: str | None = None
    description: str | None = None
    poster: str | None = None
    imdb_avg_rating: float | None = None
    imdb_rate_count: int | None = None
    tmdb_avg_rating: float | None = None
    tmdb_rate_count: int | None = None

    @model_validator(mode='after')
    def check_rating_count_pairs(self) -> 'MovieUpdateSchema':
        """Ensure that if a rating is provided, its corresponding count is also provided, and vice versa."""
        if (self.imdb_avg_rating is not None and self.imdb_rate_count is None) or (
            self.imdb_avg_rating is None and self.imdb_rate_count is not None
        ):
            raise ValueError('Both imdb_avg_rating and imdb_rate_count must be provided together.')

        if (self.tmdb_avg_rating is not None and self.tmdb_rate_count is None) or (
            self.tmdb_avg_rating is None and self.tmdb_rate_count is not None
        ):
            raise ValueError('Both tmdb_avg_rating and tmdb_rate_count must be provided together.')

        return self


class ERSMovieSchema(MovieSchema):
    """Movie schema including emotions."""

    emotions: EmotionsSchema


class RecommendationTextRead(DBMixin):
    movie_id: uuid.UUID
    formal: str | None = None
    informal: str | None = None


class RecommendationTextFormalRead(DBMixin):
    formal: str | None = None


class RecommendationTextInformalRead(DBMixin):
    informal: str | None = None


class AdvisorMovieRead(MovieSchema):
    recommendations_text: RecommendationTextRead | None = None


class AdvisorMovieFormalRead(MovieSchema):
    recommendations_text: RecommendationTextFormalRead

    @computed_field
    @property
    def advisor_suggestion(self) -> str:
        return self.recommendations_text.formal or ''


class AdvisorMovieInformalRead(MovieSchema):
    recommendations_text: RecommendationTextInformalRead

    @computed_field
    @property
    def advisor_suggestion(self) -> str:
        return self.recommendations_text.informal or ''


class MovieSearchRequest(BaseModel):
    """Request schema for searching movies."""

    query: str


class MovieSearchResponse(BaseModel):
    """Response schema for movie search results."""

    exact_match: list[MovieSchema] = []
    near_matches: list[MovieSchema] = []


class MovieDetailSchema(MovieSchema):
    """Detailed movie schema including emotions and recommendation text."""

    emotions: EmotionsSchema | None = None
    recommendations_text: RecommendationTextSchema | None = None


class MovieGalleryPreview(MovieBase):
    pass


class ReviewItem(BaseModel):
    """Schema for a single movie review."""

    text: str
    helpful: int
    unhelpful: int
    date: str


class ImdbReviewsPayloadSchema(BaseModel):
    """Payload schema for IMDB reviews."""

    imdb_id: str
    reviews: list[ReviewItem]


class MovieValidationSource(DBMixin):
    """Internal schema for loading movie metadata + LLM texts via MovieService."""

    movielens_id: str
    title: str
    year: int | None = None
    genre: str | None = None
    tmdb_poster: str | None = None
    recommendations_text: RecommendationTextRead | None = None


class MovieValidationItem(BaseModel):
    """Single trial payload sent to the study frontend."""

    movie_id: uuid.UUID
    movielens_id: str
    title: str
    year: int | None = None
    genre: str | None = None
    tmdb_poster: str | None = None
    tier: int
    tone: Literal['formal', 'informal']
    description_text: str


class ValidationMovieAssignment(BaseModel):
    """A single movie-tone assignment for a validation trial."""

    movie_id: uuid.UUID
    tier: int  # 1-indexed (1 = Head ... 5 = Long-Tail)
    tone: Literal['formal', 'informal']
