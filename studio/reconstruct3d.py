"""Photorealistic multi-view AI → 3D GLB reconstruction readiness, fal.ai pipeline, validation, and storage."""

from __future__ import annotations

import base64
import importlib.util
import json
import mimetypes
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import psutil

from . import gpu, store, vton

MAX_CUSTOM_GLB_BYTES = 96 * 1024 * 1024  # 96 MiB (handles HD PBR Tripo/Hunyuan GLBs)
FAL_QUEUE_BASE = "https://queue.fal.run"
FASHN_V16_ENDPOINT = "fal-ai/fashn/tryon/v1.6"

MESH_MODELS = {
    "tripo_h3_1": {
        "id": "tripo_h3_1",
        "label": "Tripo H3.1 Image-to-3D",
        "endpoint": "tripo3d/h3.1/image-to-3d",
        "est_cost_usd": {"standard": 0.30, "hd": 0.40},
        "multiview": False,
    },
    "tripo_h3_5_multiview": {
        "id": "tripo_h3_5_multiview",
        "label": "Tripo H3.5 Multiview-to-3D (when multiple views exist)",
        "endpoint": "tripo3d/h3.5/multiview-to-3d",
        "est_cost_usd": {"standard": 0.40, "hd": 0.50},
        "multiview": True,
    },
    "hunyuan_v3_1_pro": {
        "id": "hunyuan_v3_1_pro",
        "label": "Hunyuan 3D v3.1 Pro (PBR textures)",
        "endpoint": "fal-ai/hunyuan3d-v3.1/pro/image-to-3d",
        "est_cost_usd": {"standard": 0.70, "hd": 0.70},
        "multiview": False,
    },
}


def _read_dotenv_value(name: str) -> str:
    env_val = os.getenv(name, "").strip()
    if env_val:
        return env_val
    dotenv = store.ROOT / ".env"
    if not dotenv.is_file():
        return ""
    try:
        for line in dotenv.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, val = stripped.split("=", 1)
            if key.strip() == name:
                return val.strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def _disk_summary() -> list[dict]:
    drives = []
    for part in psutil.disk_partitions():
        if not part.fstype:
            continue
        try:
            usage = shutil.disk_usage(part.mountpoint)
            drives.append(
                {
                    "drive": part.device,
                    "free_gb": round(usage.free / 1e9, 2),
                    "total_gb": round(usage.total / 1e9, 2),
                }
            )
        except OSError:
            continue
    return drives


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _image_to_data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _paid_api_enabled() -> bool:
    return _read_dotenv_value("DHAAGA_ENABLE_PAID_API").lower() in ("1", "true", "yes")


def status() -> dict:
    """Report actual hardware, disk, and installed multi-view / 3D reconstruction prerequisites."""
    vram = gpu.vram_info()
    disks = _disk_summary()
    recommended_drive = max(disks, key=lambda d: d["free_gb"])["drive"] if disks else ""
    total_vram_gb = round((vram.get("total_mb") or 0) / 1024.0, 2) if vram else 0.0
    paid_enabled = _paid_api_enabled()
    fal_key_present = bool(_read_dotenv_value("FAL_KEY"))

    local_stages = [
        {
            "stage": "1_front_vton",
            "label": "Garment-Preserving Front Try-On (FASHN VTON v1.5)",
            "installed": vton.fashn_installed(),
            "min_vram_gb": 8.0,
            "est_disk_gb": 7.0,
            "commercial_permitted": False,
            "notes": "Single front-facing 2D image only; fashn-human-parser inherits NVIDIA SegFormer NSCL (non-commercial research).",
        },
        {
            "stage": "2_multiview",
            "label": "Consistent Multi-View Synthesis (SV3D / Era3D / Zero123++)",
            "installed": _has_module("diffusers") and _has_module("torch") and bool(_read_dotenv_value("DHAAGA_MULTIVIEW_WEIGHTS")),
            "min_vram_gb": 16.0,
            "est_disk_gb": 14.0,
            "commercial_permitted": False,
            "notes": "Generates consistent 0° / 90° / 180° / 270° views from the front try-on image. Needs >=16 GB VRAM or cloud GPU.",
        },
        {
            "stage": "3_mesh_3d",
            "label": "Multi-View → 3D Textured GLB (TRELLIS / Hunyuan3D 2.0 / TripoSR)",
            "installed": bool(_read_dotenv_value("DHAAGA_3D_WEIGHTS")) and (_has_module("trellis") or _has_module("hy3dgen") or _has_module("tsr")),
            "min_vram_gb": 16.0,
            "est_disk_gb": 18.0,
            "commercial_permitted": True,
            "notes": "Reconstructs a true rotatable 360° GLB mesh with baked PBR textures.",
        },
    ]

    cloud_providers = [
        {
            "id": "fal",
            "name": "fal.ai (FASHN v1.6 → Tripo H3.1 / H3.5 / Hunyuan3D v3.1 Pro)",
            "configured": paid_enabled and fal_key_present,
            "key_present": fal_key_present,
            "paid_opt_in": paid_enabled,
            "tryon_endpoint": FASHN_V16_ENDPOINT,
            "tryon_est_cost_usd": 0.075,
            "privacy_header": "X-Fal-Store-IO: 0",
            "auto_retry": False,
        },
        {
            "id": "custom_endpoint",
            "name": "Custom Self-Hosted GPU Endpoint",
            "configured": bool(_read_dotenv_value("DHAAGA_3D_API_URL")),
        },
    ]

    local_ready = all(s["installed"] for s in local_stages)
    cloud_ready = any(p["configured"] for p in cloud_providers)
    return {
        "pipeline_ready": local_ready or cloud_ready,
        "local_ready": local_ready,
        "cloud_ready": cloud_ready,
        "paid_api_enabled": paid_enabled,
        "auto_retry": False,
        "gpu_vram_gb": total_vram_gb,
        "gpu_name": vram.get("name", "") if vram else "",
        "disks": disks,
        "recommended_cache_drive": recommended_drive,
        "local_stages": local_stages,
        "cloud_providers": cloud_providers,
        "mesh_models": list(MESH_MODELS.values()),
        "custom_glb_import_supported": True,
        "max_custom_glb_mb": MAX_CUSTOM_GLB_BYTES // (1024 * 1024),
        "honest_note": (
            "Free local mode is active: the 360° viewer renders Dhaaga's upgraded local saree draping/zari-sheen pipeline "
            "or any uploaded reconstructed .glb. Paid cloud APIs are strictly opt-in (DHAAGA_ENABLE_PAID_API=0) with zero automatic retries."
        ),
    }


def validate_generic_glb(raw: bytes) -> dict:
    """Strictly validate a binary glTF 2.0 (.glb) file and return mesh/vertex/bounds metadata."""
    if not raw or len(raw) < 28:
        raise ValueError("File is too small to be a valid binary GLB.")
    if len(raw) > MAX_CUSTOM_GLB_BYTES:
        raise ValueError(f"GLB exceeds {MAX_CUSTOM_GLB_BYTES // (1024 * 1024)} MiB limit.")
    if raw[:4] != b"glTF" or int.from_bytes(raw[4:8], "little") != 2:
        raise ValueError("File must be a valid glTF 2.0 binary (.glb).")
    declared_len = int.from_bytes(raw[8:12], "little")
    if declared_len > len(raw):
        raise ValueError("GLB file appears truncated.")
    json_len = int.from_bytes(raw[12:16], "little")
    json_type = int.from_bytes(raw[16:20], "little")
    if json_type != 0x4E4F534A or 20 + json_len > len(raw):
        raise ValueError("GLB JSON chunk is invalid.")
    try:
        spec = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("GLB JSON metadata could not be parsed.") from exc

    bin_header = 20 + json_len
    if bin_header + 8 > len(raw):
        raise ValueError("GLB binary buffer chunk is missing.")
    bin_len = int.from_bytes(raw[bin_header : bin_header + 4], "little")
    bin_type = raw[bin_header + 4 : bin_header + 8]
    if bin_type != b"BIN\0":
        raise ValueError("GLB binary chunk header is invalid.")
    binary = raw[bin_header + 8 :]
    if len(binary) < bin_len:
        raise ValueError("GLB binary chunk is truncated.")

    meshes = spec.get("meshes") or []
    if not meshes:
        raise ValueError("GLB contains no 3D meshes.")
    accessors = spec.get("accessors") or []
    views = spec.get("bufferViews") or []

    total_verts = 0
    for mesh in meshes:
        for prim in mesh.get("primitives") or []:
            pos_idx = (prim.get("attributes") or {}).get("POSITION")
            if pos_idx is None or pos_idx >= len(accessors):
                raise ValueError("GLB mesh primitive is missing POSITION coordinates.")
            acc = accessors[pos_idx]
            if acc.get("componentType") != 5126 or acc.get("type") != "VEC3":
                raise ValueError("GLB POSITION accessor must be FLOAT VEC3.")
            bv_idx = acc.get("bufferView")
            if bv_idx is None or bv_idx >= len(views):
                raise ValueError("GLB POSITION accessor references an invalid bufferView.")
            bv = views[bv_idx]
            offset = int(acc.get("byteOffset", 0)) + int(bv.get("byteOffset", 0))
            size = int(acc.get("count", 0)) * 12
            if offset + size > len(binary) or acc.get("count", 0) <= 0:
                raise ValueError("GLB POSITION buffer is out of bounds or empty.")
            total_verts += int(acc["count"])

    return {
        "valid": True,
        "bytes": len(raw),
        "mesh_count": len(meshes),
        "material_count": len(spec.get("materials") or []),
        "texture_count": len(spec.get("textures") or []),
        "vertex_count": total_verts,
    }


def custom_glb_path(uid: str) -> Path:
    return store.directory(uid) / "reconstructed.glb"


def custom_glb_meta_path(uid: str) -> Path:
    return store.directory(uid) / "reconstructed.json"


def tryon_image_path(uid: str) -> Path:
    return store.directory(uid) / "reconstructed_tryon.png"


def save_custom_glb(
    uid: str,
    raw: bytes,
    filename: str = "reconstructed.glb",
    source: str = "upload",
    extra: dict | None = None,
) -> dict:
    store.read(uid)
    info = validate_generic_glb(raw)
    pdir = store.directory(uid)
    tmp_glb = pdir / "reconstructed.glb.tmp"
    tmp_glb.write_bytes(raw)
    tmp_glb.replace(custom_glb_path(uid))
    meta = {
        **info,
        "filename": Path(filename.replace("\\", "/")).name[:96] or "reconstructed.glb",
        "source": source[:64],
        "uploaded": datetime.now(timezone.utc).isoformat(),
        "url": f"/api/photos/{uid}/model/custom",
        "viewer_url": f"/stage/?id={uid}&source=custom",
        "has_tryon_image": tryon_image_path(uid).is_file(),
        "tryon_url": f"/api/photos/{uid}/reconstruct3d/tryon" if tryon_image_path(uid).is_file() else "",
    }
    if extra:
        meta.update(extra)
    tmp_meta = pdir / "reconstructed.json.tmp"
    tmp_meta.write_text(json.dumps(meta, indent=2), encoding="utf8")
    tmp_meta.replace(custom_glb_meta_path(uid))
    return meta


def get_custom_glb_meta(uid: str) -> dict | None:
    store.read(uid)
    mp = custom_glb_meta_path(uid)
    gp = custom_glb_path(uid)
    if mp.is_file() and gp.is_file():
        meta = json.loads(mp.read_text(encoding="utf8"))
        meta["has_tryon_image"] = tryon_image_path(uid).is_file()
        meta["tryon_url"] = f"/api/photos/{uid}/reconstruct3d/tryon" if meta["has_tryon_image"] else ""
        return meta
    return None


def _fal_error_detail(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        detail = data.get("detail") or data.get("error") or data.get("message")
        if detail:
            return str(detail)[:220]
    except Exception:
        pass
    return ""


def _fal_queue_run(
    client: httpx.Client,
    endpoint: str,
    payload: dict,
    api_key: str,
    store_io: bool = False,
    poll_interval: float = 2.0,
    max_wait_sec: float = 300.0,
) -> dict:
    """Submit a job to fal.ai's async queue API, poll until COMPLETED, and return output JSON."""
    headers = {
        "Authorization": f"Key {api_key}",
        "Content-Type": "application/json",
        "X-Fal-Store-IO": "1" if store_io else "0",
    }
    submit_url = f"{FAL_QUEUE_BASE}/{endpoint}"
    sub = client.post(submit_url, json=payload, headers=headers)
    if sub.status_code >= 400:
        reason = _fal_error_detail(sub)
        suffix = f" — {reason}" if reason else ""
        raise RuntimeError(f"fal.ai submit failed for {endpoint} (HTTP {sub.status_code}){suffix}")
    sub_data = sub.json()
    status_url = sub_data.get("status_url")
    response_url = sub_data.get("response_url")
    if not status_url or not response_url:
        raise RuntimeError(f"fal.ai queue response missing tracking URLs for {endpoint}.")

    deadline = time.monotonic() + max_wait_sec
    while time.monotonic() < deadline:
        st = client.get(status_url, headers=headers)
        if st.status_code >= 400:
            raise RuntimeError(f"fal.ai status check failed for {endpoint} (HTTP {st.status_code}).")
        st_data = st.json()
        state = str(st_data.get("status", "")).upper()
        if state == "COMPLETED":
            out = client.get(response_url, headers=headers)
            if out.status_code >= 400:
                raise RuntimeError(f"fal.ai result fetch failed for {endpoint} (HTTP {out.status_code}).")
            return out.json()
        if state in ("FAILED", "ERROR", "CANCELLED"):
            err = st_data.get("error") or st_data.get("detail") or "Unknown failure"
            raise RuntimeError(f"fal.ai job {state.lower()} for {endpoint}: {err}")
        time.sleep(poll_interval)
    raise TimeoutError(f"fal.ai job timed out after {int(max_wait_sec)}s for {endpoint}.")


def _extract_glb_url(result: dict) -> str:
    urls = result.get("model_urls") or {}
    for candidate in (
        (urls.get("pbr_model") or {}).get("url"),
        (urls.get("glb") or {}).get("url"),
        (result.get("model_mesh") or {}).get("url"),
        (result.get("model_glb") or {}).get("url"),
        result.get("glb_url"),
    ):
        if isinstance(candidate, str) and candidate.startswith("https://"):
            return candidate
    raise RuntimeError("3D model response did not contain a downloadable GLB URL.")


def _run_fal_pipeline(
    uid: str,
    api_key: str,
    mesh_model: str = "tripo_h3_1",
    texture_quality: str = "standard",
    garment_photo_type: str = "auto",
    store_io: bool = False,
) -> dict:
    """Run Stage 1 (FASHN v1.6 try-on on Model_Neutral.png) → Stage 2 (3D GLB) via fal.ai."""
    doc = store.read(uid)
    pdir = store.directory(uid)
    garment_path = pdir / ("original." + doc["ext"])
    model_photo = vton.neutral_model_photo()
    if not model_photo:
        raise FileNotFoundError("Neutral full-body model photo (samples/Model_Neutral.png) not found.")
    spec = MESH_MODELS.get(mesh_model)
    if not spec:
        raise ValueError(f"Unknown mesh model '{mesh_model}'.")
    tex_tier = "hd" if texture_quality.lower() == "hd" else "standard"
    if garment_photo_type not in ("auto", "flat-lay", "on-model"):
        garment_photo_type = "auto"

    with httpx.Client(timeout=120.0, follow_redirects=True) as client:
        # Stage 1: FASHN Virtual Try-On v1.6 (returns photorealistic 864x1296 front image)
        vton_payload = {
            "model_image": _image_to_data_uri(model_photo),
            "garment_image": _image_to_data_uri(garment_path),
            "category": "one-pieces",
            "garment_photo_type": garment_photo_type,
            "mode": "quality",
            "num_samples": 1,
        }
        vton_res = _fal_queue_run(client, FASHN_V16_ENDPOINT, vton_payload, api_key, store_io=store_io)
        images = vton_res.get("images") or []
        tryon_url = images[0].get("url") if images and isinstance(images[0], dict) else ""
        if not tryon_url:
            raise RuntimeError("FASHN v1.6 did not return a try-on image URL.")
        tryon_img_res = client.get(tryon_url)
        if tryon_img_res.status_code >= 400 or not tryon_img_res.content:
            raise RuntimeError("Could not download generated FASHN v1.6 try-on image.")
        tmp_tryon = pdir / "reconstructed_tryon.png.tmp"
        tmp_tryon.write_bytes(tryon_img_res.content)
        tmp_tryon.replace(tryon_image_path(uid))

        # Stage 2: Image → Textured PBR GLB (Tripo H3.1 or Hunyuan 3D v3.1 Pro)
        if spec["multiview"]:
            mesh_endpoint = "tripo3d/h3.1/image-to-3d"
            mesh_payload = {"image_url": tryon_url, "texture": "HD" if tex_tier == "hd" else "standard"}
            fallback_note = "Single front view generated by FASHN v1.6; routed to single-view Tripo H3.1."
        elif mesh_model == "hunyuan_v3_1_pro":
            mesh_endpoint = spec["endpoint"]
            mesh_payload = {"input_image_url": tryon_url, "enable_pbr": True}
            fallback_note = ""
        else:
            mesh_endpoint = spec["endpoint"]
            mesh_payload = {"image_url": tryon_url, "texture": "HD" if tex_tier == "hd" else "standard"}
            fallback_note = ""

        mesh_res = _fal_queue_run(client, mesh_endpoint, mesh_payload, api_key, store_io=store_io)
        glb_url = _extract_glb_url(mesh_res)
        glb_dl = client.get(glb_url)
        if glb_dl.status_code >= 400 or not glb_dl.content:
            raise RuntimeError("Could not download generated GLB file.")

    est_cost = round(0.075 + spec["est_cost_usd"].get(tex_tier, 0.30), 3)
    return save_custom_glb(
        uid,
        glb_dl.content,
        filename=f"{uid[:8]}-{mesh_model}.glb",
        source=f"fal:{FASHN_V16_ENDPOINT}->{mesh_endpoint}",
        extra={
            "tryon_endpoint": FASHN_V16_ENDPOINT,
            "mesh_endpoint": mesh_endpoint,
            "texture_quality": tex_tier,
            "est_cost_usd": est_cost,
            "store_io": store_io,
            "fallback_note": fallback_note,
        },
    )


def _call_custom_endpoint(uid: str, endpoint: str) -> dict:
    """POST the uploaded saree photo + crops to a user-hosted multi-view 3D GLB endpoint."""
    if not endpoint.startswith(("https://", "http://127.0.0.1", "http://localhost")):
        raise ValueError("DHAAGA_3D_API_URL must be HTTPS (or localhost/127.0.0.1 for local GPU server).")
    doc = store.read(uid)
    pdir = store.directory(uid)
    orig = pdir / ("original." + doc["ext"])
    files = [("photo", (orig.name, orig.read_bytes(), "application/octet-stream"))]
    for part in ("body", "border", "pallu", "blouse"):
        cp = pdir / f"{part}.png"
        if cp.is_file():
            files.append((part, (cp.name, cp.read_bytes(), "image/png")))
    headers = {}
    token = _read_dotenv_value("DHAAGA_3D_API_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with httpx.Client(timeout=180.0) as client:
        res = client.post(endpoint, files=files, headers=headers)
    if res.status_code >= 400:
        raise RuntimeError(f"3D reconstruction endpoint returned HTTP {res.status_code}.")
    return save_custom_glb(uid, res.content, filename=f"{uid[:8]}-reconstructed.glb", source="custom_endpoint")


def trigger_reconstruction(
    uid: str,
    consent: bool = False,
    provider: str = "auto",
    mesh_model: str = "tripo_h3_1",
    texture_quality: str = "standard",
    garment_photo_type: str = "auto",
    store_io: bool = False,
) -> dict:
    """Run opt-in paid fal.ai or self-hosted endpoint only when explicitly enabled, else refuse honestly."""
    store.read(uid)
    if not consent:
        raise PermissionError("Explicit user consent is required before running AI 3D reconstruction.")
    endpoint = _read_dotenv_value("DHAAGA_3D_API_URL")
    if endpoint and provider in ("auto", "custom_endpoint"):
        return _call_custom_endpoint(uid, endpoint)
    if provider == "fal" or (provider == "auto" and _paid_api_enabled() and _read_dotenv_value("FAL_KEY")):
        if not _paid_api_enabled():
            raise PermissionError(
                "Paid cloud AI APIs are disabled (opt-in only). Set DHAAGA_ENABLE_PAID_API=1 in Dhaaga/.env to enable fal.ai."
            )
        fal_key = _read_dotenv_value("FAL_KEY")
        if fal_key:
            return _run_fal_pipeline(
                uid,
                fal_key,
                mesh_model=mesh_model,
                texture_quality=texture_quality,
                garment_photo_type=garment_photo_type,
                store_io=store_io,
            )
    st = status()
    missing = [s["label"] for s in st["local_stages"] if not s["installed"]]
    raise NotImplementedError(
        "Paid API generation is disabled (opt-in only) and no self-hosted 3D endpoint is configured. "
        f"Missing local stages: {'; '.join(missing)}. "
        "Free local draping/zari textures remain active in Try on in 3D, or upload a .glb directly."
    )
