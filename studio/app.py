"""Dhaaga runs as a private single-user loopback application."""

import logging
import os
import shutil
import threading
import time
from typing import Literal
from urllib.parse import urlsplit

import cv2
import numpy as np
from fastapi import FastAPI, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt

from . import accounts, avatar, classify, collections, colour, drapes, fabrics, gpu, integrations, llm_assistant, model_manager, models_lib, multiimage, products, providers, reconstruct3d, saree_library, segmentation, seo, store, tailor, vision, vton
from .design import routes as design_routes, versions as design_versions
from .tailor import STAGE
from .tools import interpret, parse_recolour_command

log = logging.getLogger("dhaaga")

app = FastAPI(
    title="Dhaaga Studio", version="1.1", docs_url="/api/docs", redoc_url=None
)
workers = threading.BoundedSemaphore(2)
P = "/api/photos/{uid}"


def allowed_hosts():
    if store.public_mode():
        return {
            h.strip().lower()
            for h in (os.getenv("DHAAGA_ALLOWED_HOSTS") or "localhost,127.0.0.1,[::1],testserver").split(",")
            if h.strip()
        }
    return {"localhost", "127.0.0.1", "[::1]", "testserver"}


def allowed_origins():
    if not store.public_mode():
        return set()
    return {
        o.strip().rstrip("/")
        for o in os.getenv("DHAAGA_ORIGINS", "").split(",")
        if o.strip()
    }


@app.middleware("http")
async def local_only(request: Request, call_next):
    host = (request.headers.get("host") or "").lower()
    hostname = host.split(":")[0].strip("[]")
    if hostname not in allowed_hosts():
        return JSONResponse({"detail": "This host is not allowed."}, 403)
    origin = request.headers.get("origin")
    trusted = origin and origin.rstrip("/") in allowed_origins()
    if origin and urlsplit(origin).netloc != host and not trusted:
        return JSONResponse({"detail": "Open the studio on its configured host."}, 403)
    if (
        request.headers.get("sec-fetch-site") == "cross-site"
        and request.url.path.startswith("/api/")
        and not trusted
    ):
        return JSONResponse({"detail": "Cross-site access is disabled."}, 403)
    n = request.headers.get("content-length", "0")
    if not n.isdecimal() or int(n) > vision.LIMIT + 65536:
        return JSONResponse({"detail": "Choose a photo up to 16 MB."}, 413)
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["X-Frame-Options"] = "SAMEORIGIN"
    r.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self' blob:; object-src 'none'; frame-src 'self'; frame-ancestors 'self'"
    if os.getenv("DHAAGA_HSTS") == "1" or (store.public_mode() and os.getenv("DHAAGA_SECURE_COOKIES") == "1"):
        r.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    r.headers["Cache-Control"] = "private, no-store"
    return r


@app.middleware("http")
async def require_account(request: Request, call_next):
    if not store.public_mode():
        return await call_next(request)
    path = request.url.path
    if not path.startswith("/api/") or path.startswith("/api/auth/") or path == "/api/status":
        return await call_next(request)
    auth = request.headers.get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else request.cookies.get(accounts.COOKIE)
    owner = accounts.owner_from_token(token)
    if not owner:
        return JSONResponse({"detail": "Sign in to use Dhaaga."}, 401)
    try:
        accounts.check_rate(owner)
    except PermissionError as exc:
        return JSONResponse({"detail": str(exc)}, 429)
    request.state.owner = owner
    with store.scoped(owner):
        return await call_next(request)


REDACT = {
    "photo", "file", "image", "url", "ticket", "photo_base64", "body",
    "prompt", "mask", "logo", "image_base64", "mask_base64", "preview_base64",
    "geometry", "editing_params", "selected_region",
    "design_id", "version_id", "origin_photo_id", "parent_version_id",
    "copy_from_version_id",
}


def _safe_value(key, value):
    if key.lower() in REDACT:
        return f"<{key}>"
    if isinstance(value, dict):
        return {k: _safe_value(k, v) for k, v in value.items()}
    if isinstance(value, list):
        return f"<list:{len(value)}>"
    if isinstance(value, str) and len(value) > 96:
        return value[:96] + "..."
    return value


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    params = {
        k: _safe_value(k, v)
        for k, v in request.query_params.items()
        if k.lower() not in REDACT
    }
    try:
        response = await call_next(request)
    except Exception:
        log.exception(
            "request_failed method=%s path=%s params=%s",
            request.method,
            request.url.path,
            params,
        )
        raise
    if (
        request.url.path.startswith("/api/")
        or request.url.path == "/stage/"
        or response.status_code >= 400
    ):
        log.info(
            "request method=%s path=%s status=%s ms=%s params=%s",
            request.method,
            request.url.path,
            response.status_code,
            round((time.perf_counter() - start) * 1000, 1),
            params,
        )
    return response


@app.exception_handler(FileNotFoundError)
def missing(request, exc):
    log.info("not_found path=%s", request.url.path)
    return JSONResponse({"detail": "That photo or detail is unavailable."}, 404)


@app.exception_handler(ValueError)
def invalid(request, exc):
    log.info("bad_request path=%s detail=%s", request.url.path, str(exc)[:160])
    return JSONResponse({"detail": str(exc)[:260]}, 400)


@app.exception_handler(PermissionError)
def limited(request, exc):
    log.info("rate_limited path=%s detail=%s", request.url.path, str(exc)[:160])
    return JSONResponse({"detail": str(exc)[:260]}, 429)


class Account(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=256)


def _session_response(owner, token):
    r = JSONResponse({"user": owner})
    r.set_cookie(value=token, **accounts.cookie_flags())
    return r


@app.get("/api/auth/me")
def auth_me(request: Request):
    if not store.public_mode():
        return {"auth_required": False, "user": None, "limits": None}
    auth = request.headers.get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else request.cookies.get(accounts.COOKIE)
    owner = accounts.owner_from_token(token)
    return {"auth_required": True, "user": owner, "limits": accounts.limits()}


@app.post("/api/auth/register")
def auth_register(data: Account):
    if not store.public_mode():
        raise ValueError("Account sign-in is only used in public mode.")
    owner, token = accounts.register(data.username, data.password)
    return _session_response(owner, token)


@app.post("/api/auth/login")
def auth_login(data: Account):
    if not store.public_mode():
        raise ValueError("Account sign-in is only used in public mode.")
    owner, token = accounts.login(data.username, data.password)
    return _session_response(owner, token)


@app.post("/api/auth/logout")
def auth_logout(request: Request):
    token = request.cookies.get(accounts.COOKIE)
    accounts.logout(token)
    r = JSONResponse({"signed_out": True})
    r.delete_cookie(key=accounts.COOKIE, path="/")
    return r


@app.get("/api/drapes")
def list_drapes():
    return {"drapes": drapes.list_drapes()}


@app.get("/api/fabrics")
def list_fabrics():
    return {"fabrics": fabrics.list_fabrics()}


@app.get("/api/status")
def status():
    return {
        "auth_required": store.public_mode(),
        "vision": integrations.enabled("OPENAI_API_KEY"),
        "firebase": integrations.enabled("DHAAGA_BUCKET"),
        "storage": "local",
        "samples": store.SAMPLES,
        "cuda": segmentation.cuda_info(),
        "segmentation": segmentation.status(),
        "providers": providers.compatibility_report(),
        "design": design_versions.status(),
        "gpu": gpu.telemetry(),
        "vton": vton.status(),
    }


@app.post("/api/links/analyse-multi")
def analyse_multi(payload: dict):
    ticket = str((payload or {}).get("ticket", "")).strip()
    if not ticket:
        raise HTTPException(400, "Provide a preview ticket.")
    try:
        listing = products.resolve(ticket)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not listing.photos:
        raise HTTPException(400, "No photos available in this preview.")
    return multiimage.analyse_multi_images([p.raw for p in listing.photos])


@app.post("/api/avatar/analyse-face")
async def avatar_analyse_face(photo: UploadFile):
    raw = await photo.read(vision.LIMIT + 1)
    try:
        im, _ = vision.decode(raw)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return avatar.estimate_face_and_tone(im)


@app.get("/api/avatar/profile")
def avatar_get_profile():
    return avatar.load_profile()


@app.put("/api/avatar/profile")
def avatar_save_profile(payload: dict):
    return avatar.save_profile(payload or {})


@app.delete("/api/avatar/profile")
def avatar_reset_profile():
    return avatar.reset_profile()


@app.get("/api/vton/status")
def vton_status():
    return {**vton.status(), "output_presets": vton.OUTPUT_PRESETS}


@app.get("/api/sarees/library")
def saree_library_list(q: str = "", region: str = ""):
    return saree_library.list_varieties(q=q, region=region)


@app.get("/api/sarees/library/{vid}")
def saree_library_item(vid: str):
    item = saree_library.get_variety(vid)
    if not item:
        raise HTTPException(404, "Saree variety not found.")
    return item


@app.get("/api/vton/jobs")
def vton_jobs_list(uid: str | None = None):
    return {"jobs": vton.list_jobs(uid=uid)}


@app.post("/api/vton/jobs")
def vton_jobs_enqueue(payload: dict):
    uid = str((payload or {}).get("uid", "")).strip()
    if not uid:
        raise HTTPException(400, "uid is required.")
    store.read(uid)
    return vton.enqueue_job(
        uid=uid,
        mode=str(payload.get("mode", "ai_model")),
        provider=str(payload.get("provider", "fashn_vton_1_5")),
        quality=str(payload.get("quality", "standard")),
        category=str(payload.get("category", "one-pieces")),
    )


@app.post("/api/vton/jobs/{job_id}/cancel")
def vton_jobs_cancel(job_id: str):
    job = vton.cancel_job(job_id)
    if not job:
        raise HTTPException(404, "VTON job not found.")
    return job


@app.post("/api/vton/jobs/{job_id}/retry")
def vton_jobs_retry(job_id: str):
    job = vton.retry_job(job_id)
    if not job:
        raise HTTPException(404, "VTON job not found.")
    return job


@app.get("/api/collections")
def collections_get(request: Request):
    owner = getattr(request.state, "owner", None) or "local"
    return collections.get_collections(owner)


@app.post("/api/collections/favourite/{uid}")
def collections_toggle_fav(uid: str, request: Request):
    store.read(uid)
    owner = getattr(request.state, "owner", None) or "local"
    return collections.toggle_favourite(owner, uid)


@app.post("/api/collections/recent/{uid}")
def collections_record_recent(uid: str, request: Request):
    store.read(uid)
    owner = getattr(request.state, "owner", None) or "local"
    return collections.record_recent(owner, uid)


@app.post("/api/collections/compare")
def collections_compare(payload: dict):
    uids = list((payload or {}).get("uids") or [])
    if not uids:
        raise HTTPException(400, "Provide at least one uid.")
    return collections.compare_sarees(uids)


@app.post("/api/recolour/parse")
def recolour_parse(payload: dict):
    try:
        return parse_recolour_command(str((payload or {}).get("prompt", "")))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/robots.txt")
def robots_txt(request: Request):
    return Response(seo.build_robots_txt(str(request.base_url)), media_type="text/plain")


@app.get("/sitemap.xml")
def sitemap_xml(request: Request):
    return Response(seo.build_sitemap_xml(str(request.base_url)), media_type="application/xml")


@app.get("/api/seo/locales")
def seo_locales():
    return {"locales": seo.LOCALES}


@app.get("/api/seo/audit")
def seo_audit_route(request: Request):
    return seo.seo_audit(str(request.base_url))


@app.get(P + "/seo")
def photo_seo_route(uid: str, request: Request):
    doc = store.read(uid)
    return seo.generate_product_seo(doc, str(request.base_url))


@app.get("/api/vton/framing-guide")
def vton_framing_guide():
    return models_lib.framing_guide()


@app.get("/api/models/manager")
def model_manager_status(request: Request):
    owner = getattr(request.state, "owner", None) or "local"
    return model_manager.get_manager_status(owner)


@app.post("/api/models/manager/active")
def model_manager_switch(payload: dict, request: Request):
    owner = getattr(request.state, "owner", None) or "local"
    cap = str((payload or {}).get("capability", "")).strip()
    mid = str((payload or {}).get("model_id", "")).strip()
    try:
        return model_manager.set_active_model(owner, cap, mid)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/models")
def list_models_route(request: Request):
    owner = getattr(request.state, "owner", None) or "local"
    return models_lib.list_models(owner)


@app.post("/api/models/custom")
async def upload_custom_model_route(request: Request, photo: UploadFile, name: str = Form("Custom Model")):
    owner = getattr(request.state, "owner", None) or "local"
    raw = await photo.read()
    if len(raw) > 16 << 20:
        raise HTTPException(413, "Model photo too large (max 16 MB).")
    try:
        return models_lib.upload_custom_model(owner, name, raw)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/api/models/{model_id}/favourite")
def toggle_model_favourite_route(model_id: str, request: Request):
    owner = getattr(request.state, "owner", None) or "local"
    return models_lib.toggle_favourite(owner, model_id)


@app.post("/api/models/reset")
def reset_models_route(request: Request):
    owner = getattr(request.state, "owner", None) or "local"
    return models_lib.reset_default(owner)


@app.delete("/api/models/custom/{model_id}")
def delete_custom_model_route(model_id: str, request: Request):
    owner = getattr(request.state, "owner", None) or "local"
    if not models_lib.delete_custom_model(owner, model_id):
        raise HTTPException(404, "Custom model not found.")
    return {"deleted": model_id}


@app.post(P + "/vton")
async def run_vton(uid: str, request: Request):
    store.read(uid)
    ctype = (request.headers.get("content-type") or "").lower()
    owner = getattr(request.state, "owner", None) or "local"
    temp_person = None
    model_id = None
    try:
        if "multipart/form-data" in ctype:
            form = await request.form()
            consent = str(form.get("consent", "")).lower() in ("1", "true", "yes", "on")
            provider = str(form.get("provider", "fashn_vton_1_5"))
            category = str(form.get("category", "one-pieces"))
            mode = str(form.get("mode", "personal_vton"))
            quality = str(form.get("quality", "standard"))
            pose = str(form.get("pose", "front"))
            model_id = str(form.get("model_id", "")).strip() or None
            up = form.get("person_photo")
            if up is not None and hasattr(up, "read"):
                raw = await up.read(vision.LIMIT + 1)
                im, _ = vision.decode(raw)
                tmp_dir = gpu.cache_dir() / "tmp"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                temp_person = tmp_dir / f"vton_person_{uid}.png"
                im.save(temp_person, "PNG")
        else:
            try:
                body = await request.json()
            except Exception:
                body = {}
            body = body or {}
            consent = bool(body.get("consent", False))
            provider = str(body.get("provider", "fashn_vton_1_5"))
            category = str(body.get("category", "one-pieces"))
            mode = str(body.get("mode", "ai_model"))
            quality = str(body.get("quality", "standard"))
            pose = str(body.get("pose", "front"))
            model_id = str(body.get("model_id", "")).strip() or None

        resolved_person = temp_person
        if resolved_person is None and model_id:
            resolved_person = models_lib.resolve_model_photo(owner, model_id)
            if resolved_person:
                models_lib.record_history(owner, model_id)

        return vton.run_vton(
            uid,
            consent=consent,
            provider=provider,
            person_path=resolved_person,
            category=category,
            mode=mode,
            quality=quality,
            pose=pose,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc
    finally:
        if temp_person and temp_person.is_file():
            try:
                temp_person.unlink()
            except OSError:
                pass


@app.get(P + "/vton/{filename}")
def get_vton_image(uid: str, filename: str):
    store.read(uid)
    if "/" in filename or "\\" in filename or not filename.startswith("vton_") or not filename.endswith(".png"):
        raise HTTPException(400, "Invalid VTON output filename.")
    target = store.directory(uid) / filename
    if not target.is_file():
        raise HTTPException(404, "VTON preview not found.")
    return FileResponse(target, media_type="image/png")


@app.get(P + "/classify")
def classify_photo(uid: str):
    doc = store.read(uid)
    path = store.directory(uid)
    src = path / ("original." + doc["ext"])
    from PIL import Image

    with Image.open(src) as im:
        return classify.classify_input(im, doc.get("layout", "auto"))


@app.get(P + "/accuracy-check")
def accuracy_check(uid: str):
    doc = store.read(uid)
    path = store.directory(uid)
    colour_metrics = None
    body_path = path / "body.png"
    if doc["parts"]["body"]["box"] and body_path.is_file():
        from PIL import Image
        import io

        tex_bytes = tailor.maps(doc, path)["Body"]
        with Image.open(body_path) as ref_im, Image.open(io.BytesIO(tex_bytes)) as tex_im:
            colour_metrics = colour.compare_images_ciede2000(ref_im, tex_im)
    return {
        "id": uid,
        "colour_check": colour_metrics,
        "product_match": doc.get("product") or None,
        "segmentation": doc.get("analysis") or {},
        "viewing_modes": vton.status()["modes"],
        "honest_note": "Measurements reflect actual pixel/colour comparisons (CIEDE2000). No fabricated confidence score is shown.",
    }


@app.get("/api/photos/{uid}/colour-check")
def colour_check(uid: str):
    doc = store.read(uid)
    path = store.directory(uid)
    body_path = path / "body.png"
    if not doc["parts"]["body"]["box"] or not body_path.is_file():
        raise HTTPException(400, "Select a body area before checking colour accuracy.")
    from PIL import Image
    import io

    tex_bytes = tailor.maps(doc, path)["Body"]
    with Image.open(body_path) as ref_im, Image.open(io.BytesIO(tex_bytes)) as tex_im:
        metrics = colour.compare_images_ciede2000(ref_im, tex_im)
    return {"id": uid, "part": "body", "metrics": metrics}


@app.get("/api/photos")
def photos():
    return store.history()


@app.post("/api/photos")
def upload(
    photo: UploadFile,
    layout: str = Form("auto"),
    cloud: bool = Form(False),
    ticket: str = Form(""),
):
    with workers:
        item = products.resolve(ticket) if ticket else None
        doc = store.create(
            photo.file.read(vision.LIMIT + 1),
            photo.filename or "Photo",
            layout,
            cloud,
            product={**item.info, "source": "upload"} if item else None,
        )
        if ticket:
            products.forget(ticket)
        return doc


@app.post("/api/sample/{which}")
def demo(which: Literal["flat", "worn"]):
    with workers:
        name = store.SAMPLES[which]
        return store.create((store.ROOT / "samples" / name).read_bytes(), name)


class Preview(BaseModel):
    url: str = Field(min_length=1, max_length=4096)


class Link(BaseModel):
    url: str = Field(default="", max_length=4096)
    ticket: str = Field(default="", max_length=64)
    index: int = Field(default=0, ge=0, le=4)
    layout: Literal["auto", "flat", "worn"] = "auto"
    cloud: bool = False


@app.post("/api/links/preview")
def check_product(link: Preview):
    with workers:
        return products.preview(link.url)


@app.post("/api/import")
def product(link: Link):
    """Accept a user-selected preview or the previous one-step URL request."""
    if bool(link.url) == bool(link.ticket):
        raise ValueError("Provide one product link or one preview ticket.")
    with workers:
        listing = (
            products.resolve(link.ticket) if link.ticket else products.inspect(link.url)
        )
        if not listing.photos:
            raise ValueError(listing.note or "Upload a saved product photo.")
        doc = products.analyse(listing, link.index, link.layout, link.cloud)
        if link.ticket:
            products.forget(link.ticket)
        return doc


@app.get(P)
def project(uid: str):
    return store.read(uid)


@app.delete(P)
def remove(uid: str):
    with store.lock:
        store.read(uid)
        shutil.rmtree(store.directory(uid))
        return {"removed": True}


class Edit(BaseModel):
    box: list[StrictInt] | None
    revision: int


class Redetect(BaseModel):
    revision: int
    layout: Literal["auto", "flat", "worn"] | None = None
    reset: bool = False


@app.put(P + "/regions/{part}")
def edit(uid: str, part: str, data: Edit):
    return store.change(uid, part, data.box, data.revision)


@app.post(P + "/detect")
def redetect(uid: str, data: Redetect):
    return store.redetect(uid, data.layout, data.revision, data.reset)


@app.get(P + "/image/{part}")
def show(uid: str, part: str, clarity: bool = False, download: bool = False):
    p = store.image_file(uid, part, clarity)
    return FileResponse(p, filename=p.name if download else None)


@app.get(P + "/original")
def original(uid: str):
    p = store.directory(uid) / ("original." + store.read(uid)["ext"])
    return FileResponse(p, filename=p.name)


@app.get(P + "/mask")
def mask(uid: str):
    """Transparent-background cutout using the estimated saree silhouette."""
    store.read(uid)
    return FileResponse(store.directory(uid) / "foreground.png", filename="Dhaaga-cutout.png")


@app.get(P + "/bundle")
def bundle(uid: str):
    return Response(
        store.archive(uid),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="Dhaaga-details.zip"'},
    )


@app.get("/api/3d/pipeline")
def reconstruct3d_status():
    return reconstruct3d.status()


@app.get(P + "/model/custom")
def get_custom_model(uid: str):
    p = reconstruct3d.custom_glb_path(uid)
    meta = reconstruct3d.get_custom_glb_meta(uid)
    if not p.is_file() or not meta:
        raise HTTPException(404, "No custom reconstructed 3D GLB uploaded for this photo.")
    return FileResponse(
        p,
        media_type="model/gltf-binary",
        filename=meta.get("filename", "Dhaaga-reconstructed.glb"),
    )


@app.get(P + "/model/custom/meta")
def get_custom_model_meta(uid: str):
    meta = reconstruct3d.get_custom_glb_meta(uid)
    if not meta:
        raise HTTPException(404, "No custom reconstructed 3D GLB uploaded for this photo.")
    return meta


@app.post(P + "/model/custom")
def upload_custom_model(uid: str, model_file: UploadFile):
    raw = model_file.file.read(reconstruct3d.MAX_CUSTOM_GLB_BYTES + 1)
    try:
        return reconstruct3d.save_custom_glb(uid, raw, model_file.filename or "reconstructed.glb")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get(P + "/reconstruct3d/tryon")
def get_reconstruct3d_tryon(uid: str):
    p = reconstruct3d.tryon_image_path(uid)
    store.read(uid)
    if not p.is_file():
        raise HTTPException(404, "No AI try-on preview generated yet for this photo.")
    return FileResponse(p, media_type="image/png", filename="Dhaaga-tryon-v1.6.png")


@app.delete(P + "/model/custom")
def delete_custom_model(uid: str):
    store.read(uid)
    reconstruct3d.custom_glb_path(uid).unlink(missing_ok=True)
    reconstruct3d.custom_glb_meta_path(uid).unlink(missing_ok=True)
    reconstruct3d.tryon_image_path(uid).unlink(missing_ok=True)
    return {"removed": True}


class ReconstructRequest(BaseModel):
    consent: bool = False
    provider: str = "auto"
    mesh_model: str = "tripo_h3_1"
    texture_quality: Literal["standard", "hd"] = "standard"
    garment_photo_type: Literal["auto", "flat-lay", "on-model"] = "auto"
    store_io: bool = False


@app.post(P + "/reconstruct3d")
def run_reconstruct3d(uid: str, req: ReconstructRequest):
    try:
        return reconstruct3d.trigger_reconstruction(
            uid,
            consent=req.consent,
            provider=req.provider,
            mesh_model=req.mesh_model,
            texture_quality=req.texture_quality,
            garment_photo_type=req.garment_photo_type,
            store_io=req.store_io,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(504, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get(P + "/model/{style}")
def try_on(
    uid: str,
    style: Literal[
        "nivi",
        "seedha",
        "atpoure",
        "nauvari",
        "madisar",
        "coorgi",
        "mekhela",
        "kunbi",
        "dhoti_modern",
        "kappulu",
        "rajrani",
        "surti",
        "mundum",
        "santhali",
        "pant_style",
    ],
    height: int | None = Query(None, ge=146, le=188),
    bust: int | None = Query(None, ge=76, le=116),
    waist: int | None = Query(None, ge=60, le=102),
    hips: int | None = Query(None, ge=84, le=128),
    shoulder: int | None = Query(None, ge=32, le=50),
    sleeve: int | None = Query(None, ge=18, le=34),
):
    fit = {
        k: v
        for k, v in (
            ("height", height),
            ("bust", bust),
            ("waist", waist),
            ("hips", hips),
            ("shoulder", shoulder),
            ("sleeve", sleeve),
        )
        if v is not None
    }
    fitted = "-fitted" if fit else ""
    return FileResponse(
        store.glb(uid, style, fit or None),
        media_type="model/gltf-binary",
        filename="Dhaaga-" + style + fitted + ".glb",
    )


@app.post(P + "/firebase")
def backup(uid: str):
    try:
        with store.lock:
            return integrations.sync_firebase(store.read(uid), store.directory(uid))
    except (ValueError, FileNotFoundError):
        raise
    except Exception as exc:
        raise HTTPException(
            502,
            "Backup failed. Check the optional Firebase install, credentials, bucket and database.",
        ) from exc


class Command(BaseModel):
    text: str = Field(min_length=1, max_length=250)
    provider: str = "offline"
    consent: bool = False


@app.get("/api/assistant/status")
def assistant_status_route():
    return llm_assistant.status()


@app.post("/api/assistant/ask")
async def assistant_ask_route(prompt: Command):
    """General/library assistant endpoint for pages without an active saree photo."""
    try:
        hist = store.history()
        if hist:
            try:
                return await llm_assistant.chat(hist[0]["id"], prompt.text, provider=prompt.provider, consent=prompt.consent)
            except ValueError:
                pass
        lib = saree_library.list_varieties(q=prompt.text)
        if lib["count"] > 0:
            return {"action": "library", "library": lib, "provider": "offline"}
        return {
            "action": "chat",
            "provider": "offline",
            "llm_reply": "Upload a saree photo or click a sample to use 3D view, border/pallu crops, and recolouring.",
        }
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


@app.post(P + "/assistant")
async def assistant(uid: str, prompt: Command):
    try:
        return await llm_assistant.chat(uid, prompt.text, provider=prompt.provider, consent=prompt.consent)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


@app.post("/api/portrait")
def portrait(photo: UploadFile):
    """Align an optional front-facing portrait to the eye line. No persistent portrait file."""
    with workers:
        im, _ = vision.decode(photo.file.read(vision.LIMIT + 1))
        frame = np.array(vision.scaled(im, 1100))
        gray = cv2.equalizeHist(cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY))

        def cascade(fn):
            return cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_" + fn + ".xml"
            )

        faces = cascade("frontalface_default").detectMultiScale(
            gray, 1.09, 5, minSize=(72, 72)
        )
        if len(faces) != 1:
            raise ValueError("Choose a clear, front-facing portrait showing one face.")
        x, y, w, h = map(int, faces[0])
        eyes = cascade("eye").detectMultiScale(
            gray[y : y + int(0.65 * h), x : x + w],
            1.08,
            5,
            minSize=(int(0.1 * w), int(0.1 * w)),
        )
        pts = sorted((x + a + dx * 0.5, y + b + dy * 0.5) for a, b, dx, dy in eyes)
        pairs = [
            (a, b)
            for a in pts
            for b in pts
            if 0.26 * w < b[0] - a[0] < 0.56 * w and abs(b[1] - a[1]) < 0.11 * h
        ]
        if pairs:
            left_eye, right_eye = min(
                pairs, key=lambda p: abs(p[1][0] - p[0][0] - 0.39 * w)
            )
        else:
            left_eye, right_eye = (
                (x + 0.308 * w, y + 0.395 * h),
                (x + 0.692 * w, y + 0.395 * h),
            )

        def tri(a, b):
            return np.float32([a, b, [a[0] + a[1] - b[1], a[1] + b[0] - a[0]]])

        matrix = cv2.getAffineTransform(
            tri(left_eye, right_eye), tri((132, 145), (268, 145))
        )
        aligned = cv2.warpAffine(
            frame, matrix, (400, 440), borderMode=cv2.BORDER_REPLICATE
        )
        ok, data = cv2.imencode(".png", cv2.cvtColor(aligned, cv2.COLOR_RGB2BGR))
        return Response(data.tobytes(), media_type="image/png")


app.include_router(design_routes.router)
app.mount("/stage", StaticFiles(directory=STAGE, html=True), name="stage")
app.mount("/samples", StaticFiles(directory=store.ROOT / "samples"), name="samples")
app.mount(
    "/", StaticFiles(directory=store.ROOT / "frontend" / "build", html=True), name="ui"
)
