"""Router for managing study steps in the admin API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from rssa_api.auth.security import get_auth0_authenticated_user, get_current_user, require_permissions
from rssa_api.data.schemas import Auth0UserSchema
from rssa_api.data.schemas.auth_schemas import UserSchema
from rssa_api.data.schemas.base_schemas import DBMixin, OrderedListItem, ReorderPayloadSchema
from rssa_api.data.schemas.study_components import (
    StudyComponentCheck,
    StudyStepPageBase,
    StudyStepPageCreate,
    StudyStepRead,
)
from rssa_api.data.services.dependencies import StudyServiceDep, StudyStepPageServiceDep, StudyStepServiceDep

from ...docs import ADMIN_STUDY_STEPS_TAG

router = APIRouter(
    prefix='/steps',
    tags=[ADMIN_STUDY_STEPS_TAG],
    dependencies=[Depends(get_auth0_authenticated_user), Depends(get_auth0_authenticated_user)],
)


@router.get('/{step_id}')
@router.get('/{step_id}/', response_model=StudyStepRead)
async def get_study_step(
    step_id: uuid.UUID,
    step_service: StudyStepServiceDep,
    study_service: StudyServiceDep,
    user: Annotated[Auth0UserSchema, Depends(get_auth0_authenticated_user)],
    current_user: Annotated[UserSchema, Depends(get_current_user)],
) -> StudyStepRead:
    """Get details of a specific study step."""
    study_step = await step_service.get(step_id, StudyStepRead)
    if not study_step:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    is_super_admin = 'admin:all' in user.permissions
    if not is_super_admin:
        has_access = await study_service.check_study_access(study_step.study_id, current_user.id, min_role='viewer')
        if not has_access:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    return study_step


@router.get('/{step_id}/pages')
@router.get('/{step_id}/pages/', response_model=list[OrderedListItem])
async def get_pages_for_study_step(
    step_id: uuid.UUID,
    page_service: StudyStepPageServiceDep,
    step_service: StudyStepServiceDep,
    study_service: StudyServiceDep,
    user: Annotated[Auth0UserSchema, Depends(require_permissions('read:pages', 'admin:all'))],
    current_user: Annotated[UserSchema, Depends(get_current_user)],
) -> list[OrderedListItem]:
    """Get pages associated with a study step."""
    step = await step_service.get(step_id, StudyComponentCheck)
    if not step:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    is_super_admin = 'admin:all' in user.permissions
    if not is_super_admin:
        has_access = await study_service.check_study_access(step.study_id, current_user.id, min_role='viewer')
        if not has_access:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    pages_from_db = await page_service.get_all(OrderedListItem, owner_id=step_id)

    return [OrderedListItem.model_validate(p) for p in pages_from_db]


@router.post('/{step_id}/pages')
@router.post('/{step_id}/pages/', status_code=status.HTTP_201_CREATED, response_model=OrderedListItem)
async def create_page_for_step(
    step_id: uuid.UUID,
    new_page_payload: StudyStepPageBase,
    step_service: StudyStepServiceDep,
    page_service: StudyStepPageServiceDep,
    study_service: StudyServiceDep,
    user: Annotated[Auth0UserSchema, Depends(require_permissions('create:pages', 'admin:all'))],
    current_user: Annotated[UserSchema, Depends(get_current_user)],
) -> OrderedListItem:
    """Create a new page for a study step."""
    step = await step_service.get(step_id, StudyComponentCheck)
    if not step:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    is_super_admin = 'admin:all' in user.permissions
    if not is_super_admin:
        has_access = await study_service.check_study_access(step.study_id, current_user.id, min_role='editor')
        if not has_access:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    new_page = StudyStepPageCreate(
        **new_page_payload.model_dump(exclude_computed_fields=True), study_id=step.study_id, study_step_id=step.id
    )
    created_page = await page_service.create(new_page, owner_id=step_id)

    return OrderedListItem.model_validate(created_page)


@router.patch('/{step_id}')
@router.patch('/{step_id}/', status_code=status.HTTP_204_NO_CONTENT)
async def update_study_step(
    step_id: uuid.UUID,
    payload: dict[str, str],
    step_service: StudyStepServiceDep,
    study_service: StudyServiceDep,
    user: Annotated[Auth0UserSchema, Depends(require_permissions('update:steps', 'admin:all'))],
    current_user: Annotated[UserSchema, Depends(get_current_user)],
) -> None:
    """Update a study step."""
    step = await step_service.get(step_id, DBMixin)
    if not step:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    is_super_admin = 'admin:all' in user.permissions
    if not is_super_admin:
        has_access = await study_service.check_study_access(step.study_id, current_user.id, min_role='editor')
        if not has_access:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    await step_service.update(step_id, payload)


@router.delete('/{step_id}')
@router.delete('/{step_id}/', status_code=status.HTTP_204_NO_CONTENT)
async def delete_study_step(
    step_id: uuid.UUID,
    step_service: StudyStepServiceDep,
    study_service: StudyServiceDep,
    user: Annotated[Auth0UserSchema, Depends(require_permissions('delete:steps', 'admin:all'))],
    current_user: Annotated[UserSchema, Depends(get_current_user)],
) -> None:
    """Delete a study step."""
    step = await step_service.get(step_id, StudyComponentCheck)
    if not step:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    is_super_admin = 'admin:all' in user.permissions
    if not is_super_admin:
        has_access = await study_service.check_study_access(step.study_id, current_user.id, min_role='editor')
        if not has_access:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    await step_service.delete(step_id)


@router.patch('/{step_id}/pages/reorder')
@router.patch('/{step_id}/pages/reorder/', status_code=status.HTTP_204_NO_CONTENT)
async def reorder_step_pages(
    step_id: uuid.UUID,
    payload: list[ReorderPayloadSchema],
    page_service: StudyStepPageServiceDep,
    study_service: StudyServiceDep,
    step_service: StudyStepServiceDep,
    user: Annotated[Auth0UserSchema, Depends(require_permissions('update:pages', 'admin:all'))],
    current_user: Annotated[UserSchema, Depends(get_current_user)],
) -> None:
    """Reorder pages within a study step."""
    step = await step_service.get(step_id, StudyComponentCheck)
    if not step:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    is_super_admin = 'admin:all' in user.permissions
    if not is_super_admin:
        has_access = await study_service.check_study_access(step.study_id, current_user.id, min_role='editor')
        if not has_access:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Study step not found.')

    pages_map = {item.id: item.order_position for item in payload}
    await page_service.reorder_items(step_id, pages_map)
