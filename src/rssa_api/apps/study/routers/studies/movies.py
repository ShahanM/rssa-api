"""Router for movie endpoints."""

import math
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from rssa_api.auth.authorization import get_current_participant, validate_study_participant
from rssa_api.data.schemas.base_schemas import PaginatedResponse
from rssa_api.data.schemas.movie_schemas import (
    MovieGalleryPreview,
    MovieSchema,
    MovieSearchRequest,
    MovieSearchResponse,
    MovieValidationItem,
    MovieValidationSource,
)
from rssa_api.data.schemas.participant_schemas import StudyParticipantRead
from rssa_api.data.services.dependencies import MovieServiceDep, StudyParticipantMovieSessionServiceDep

router = APIRouter(
    prefix='/movies',
    tags=['Movies'],
)


@router.get('/ers', response_model=list[MovieSchema])
async def get_movies_with_emotions(
    movie_service: MovieServiceDep,
    session_service: StudyParticipantMovieSessionServiceDep,
    current_participant: Annotated[StudyParticipantRead, Depends(get_current_participant)],
    offset: int = Query(0, get=0, description='The starting index of the movies to return'),
    limit: int = Query(10, ge=1, le=100, description='The maximum number of movies to return'),
):
    """Get movies for the emotion rating study step."""
    movies_to_fetch = await session_service.get_next_session_movie_ids_batch(current_participant.id, offset, limit)
    if movies_to_fetch:
        return await movie_service.get_all_cached(MovieSchema, limit=limit, offset=offset, exclude_no_emotions=True)

    return []


@router.get('/', response_model=PaginatedResponse[MovieGalleryPreview])
async def get_movies(
    movie_service: MovieServiceDep,
    session_service: StudyParticipantMovieSessionServiceDep,
    id_token: Annotated[dict[str, uuid.UUID], Depends(validate_study_participant)],
    offset: int = Query(0, get=0, description='The starting index of the movies to return'),
    limit: int = Query(10, ge=1, le=100, description='The maximum number of movies to return'),
):
    """Get a paginated list of movies."""
    movies_to_fetch = await session_service.get_next_session_movie_ids_batch(id_token['sub'], offset, limit)
    if movies_to_fetch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Could not find a valid session.')
    total_items = movies_to_fetch.total
    movies = await movie_service.get_movies_from_ids(MovieGalleryPreview, movies_to_fetch.movies)
    page_count = math.ceil(total_items / limit) if total_items > 0 else 1
    response_obj = PaginatedResponse[MovieGalleryPreview](data=movies, page_count=page_count, total=total_items)

    return response_obj


@router.post('/search', response_model=list[MovieSchema])
async def search_movie(
    request: MovieSearchRequest,
    movie_service: MovieServiceDep,
):
    """Search for movies."""
    query = request.query.strip().lower()
    exact_match = []
    near_matches: list[MovieSchema] = []
    similarity_threshold = 0.6  # Adjust as needed
    limit = 5

    if not query:
        return MovieSearchResponse()
    exact_match_result = await movie_service.get_movie_by_exact_title_search(query)

    if exact_match_result:
        exact_match = [MovieSchema.model_validate(movie) for movie in exact_match_result]
        return exact_match

    fuzzy_matches_results = await movie_service.get_movies_by_fuzzy_title_match(query, similarity_threshold, limit)

    near_matches = [MovieSchema.model_validate(match) for match in fuzzy_matches_results]

    prefix_matches_results = await movie_service.get_movies_by_title_prefix_match(query, limit)
    prefix_matches = [MovieSchema.model_validate(match) for match in prefix_matches_results]

    if prefix_matches:
        near_matches = prefix_matches + near_matches

    return near_matches


@router.get('/validation', response_model=list[MovieValidationItem])
async def get_validation_movies(
    movie_service: MovieServiceDep,
    session_service: StudyParticipantMovieSessionServiceDep,
    id_token: Annotated[dict[str, uuid.UUID], Depends(validate_study_participant)],
):
    """Get the 10 tier-balanced movie-tone pairs assigned to the current participant."""
    assignments = await session_service.get_validation_movie_assignments(id_token['sub'])
    if assignments is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Could not find a valid session.')

    movie_ids = [a.movie_id for a in assignments]
    movies = await movie_service.get_movies_from_ids(MovieValidationSource, movie_ids)
    movie_map = {m.id: m for m in movies}

    payload: list[MovieValidationItem] = []
    for assignment in assignments:
        movie = movie_map.get(assignment.movie_id)
        if not movie or not movie.recommendations_text:
            continue
        matched_text = next(
            (rt.text for rt in movie.recommendations_text if rt.tone == assignment.tone and rt.lang == 'en-US'),
            None,
        )
        if not matched_text:
            continue

        payload.append(
            MovieValidationItem(
                movie_id=movie.id,
                movielens_id=movie.movielens_id,
                title=movie.title,
                year=movie.year,
                genre=movie.genre,
                tmdb_poster=movie.tmdb_poster,
                tier=assignment.tier,
                tone=assignment.tone,
                description_text=matched_text,
            )
        )

    return payload
