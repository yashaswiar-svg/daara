"""FastAPI routes for the Phase 9 creative design workspace."""

import json

from fastapi import APIRouter, File, Form, Response, UploadFile

from studio.design import jobs as j, providers, schemas, selection as s, versions as v

router = APIRouter(prefix="/api/design", tags=["design"])


def _object(text, name):
    if text is None or not text.strip():
        return None
    try:
        value = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid {name} JSON.") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object.")
    if len(json.dumps(value)) > 4096:
        raise ValueError(f"{name} is too large.")
    return value


@router.get("/status")
def design_status():
    return v.status()


@router.post("/projects", status_code=201)
def create_project(body: schemas.NewProject):
    return v.create_project(body.origin_photo_id, body.name)


@router.get("/projects")
def list_projects():
    return {"projects": v.list_projects()}


@router.get("/projects/{pid}")
def get_project(pid: str):
    return v.get_project(pid)


@router.patch("/projects/{pid}")
def patch_project(pid: str, body: schemas.PatchProject):
    return v.patch_project(pid, body.name, body.favourite)


@router.delete("/projects/{pid}")
def delete_project(pid: str, body: schemas.Confirm | None = None):
    v.delete_project(pid, body.confirm if body else False)
    return {"deleted": pid}


@router.post("/projects/{pid}/versions", status_code=201)
def create_version(pid: str, body: schemas.NewVersion):
    image = v.decode_base64(body.image_base64) if body.image_base64 else None
    mask = v.decode_base64(body.mask_base64) if body.mask_base64 else None
    return v.add_version(
        pid,
        parent_version_id=body.parent_version_id,
        label=body.label,
        image_bytes=image,
        mask_bytes=mask,
        copy_from_version_id=body.copy_from_version_id,
        user_prompt=body.user_prompt,
        selected_region=body.selected_region,
        editing_params=body.editing_params,
        ai_model=body.ai_model,
        approval_status=body.approval_status,
    )


@router.post("/projects/{pid}/versions/upload", status_code=201)
async def upload_version(
    pid: str,
    image: UploadFile = File(...),
    parent_version_id: str = Form(...),
    label: str = Form(...),
    mask: UploadFile | None = File(None),
    user_prompt: str | None = Form(None),
    selected_region: str | None = Form(None),
    editing_params: str | None = Form(None),
    ai_model: str = Form("offline-copy"),
    approval_status: str = Form("draft"),
):
    raw = await image.read()
    raw_mask = await mask.read() if mask else None
    return v.add_version(
        pid,
        parent_version_id=parent_version_id,
        label=label,
        image_bytes=raw,
        mask_bytes=raw_mask,
        user_prompt=user_prompt,
        selected_region=_object(selected_region, "selected_region"),
        editing_params=_object(editing_params, "editing_params"),
        ai_model=ai_model,
        approval_status=approval_status,
    )


@router.get("/projects/{pid}/compare")
def compare_versions(pid: str, left: str, right: str):
    return v.compare_versions(pid, left, right)


@router.get("/projects/{pid}/selection")
def selection_state(pid: str, version_id: str):
    return s.get_session(pid, version_id)


@router.get("/projects/{pid}/selection/mask")
def selection_mask(pid: str, version_id: str):
    return Response(
        s.session_mask_png(pid, version_id),
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/projects/{pid}/selection")
def apply_selection(pid: str, body: schemas.Selection):
    return s.apply_selection(pid, body.version_id, body.tool, body.geometry, body.feather)


@router.delete("/projects/{pid}/selection")
def clear_selection(pid: str, version_id: str):
    return s.clear_session(pid, version_id)


@router.post("/projects/{pid}/preview")
def edit_preview(pid: str, body: schemas.Preview):
    return s.preview(pid, body.version_id, body.operation, body.params, body.feather, body.mask_base64)


@router.post("/projects/{pid}/save-preview", status_code=201)
def save_preview(pid: str, body: schemas.SavePreview):
    return s.save_preview(
        pid, body.parent_version_id, body.label, body.image_base64, body.mask_base64,
        body.editing_params, body.selected_region,
    )


@router.get("/providers")
def list_providers():
    return providers.catalog()


@router.get("/jobs")
def list_jobs(limit: int = 50):
    return {"jobs": j.list_jobs(limit), "max_active": j.max_active()}


@router.post("/jobs", status_code=201)
def create_job(body: schemas.NewJob):
    return j.enqueue(
        body.project_id,
        body.parent_version_id,
        body.model_id,
        body.preset,
        body.params,
    )


@router.get("/jobs/{jid}")
def get_job(jid: str):
    return j.get_job(jid)


@router.post("/jobs/{jid}/cancel")
def cancel_job(jid: str):
    return j.cancel(jid)


@router.get("/versions/{vid}")
def get_version(vid: str):
    return v.get_version(vid)


@router.get("/versions/{vid}/image")
def version_image(vid: str):
    raw, media_type = v.version_image(vid)
    return Response(raw, media_type=media_type, headers={"Cache-Control": "private, no-store"})


@router.get("/versions/{vid}/mask")
def version_mask(vid: str):
    return Response(
        v.version_mask(vid),
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )


@router.patch("/versions/{vid}")
def patch_version(vid: str, body: schemas.PatchVersion):
    return v.patch_version(vid, body.label, body.favourite, body.approval_status)


@router.delete("/versions/{vid}")
def delete_version(vid: str, body: schemas.Confirm | None = None):
    v.delete_version(vid, body.confirm if body else False)
    return {"deleted": vid}


@router.post("/versions/{vid}/restore", status_code=201)
def restore_version(vid: str):
    return v.restore_version(vid)


@router.post("/versions/{vid}/duplicate", status_code=201)
def duplicate_version(vid: str):
    return v.duplicate_version(vid)


@router.post("/versions/{vid}/branch", status_code=201)
def branch_version(vid: str):
    return v.branch_version(vid)
