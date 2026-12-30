"""Phase 10.11 & 10.20: Three viewing modes and local-first AI Virtual Try-On adapter."""

import json
import os
import subprocess
import threading
import time
import uuid
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image

from . import classify, drape_ref, gpu, segmentation, store

ROOT = Path(__file__).resolve().parents[1]


def vton_python() -> Path:
    raw = os.getenv("DHAAGA_VTON_PYTHON", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    local = ROOT / ".venv-vton" / "Scripts" / "python.exe"
    return local if local.is_file() else (ROOT.parent / ".venv-vton" / "Scripts" / "python.exe")


def vton_weights() -> Path:
    raw = os.getenv("DHAAGA_VTON_WEIGHTS", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    local = ROOT / ".cache" / "fashn-vton-1.5" / "weights"
    return local if local.is_dir() else (ROOT.parent / ".cache" / "fashn-vton-1.5" / "weights")


def fashn_installed() -> bool:
    return vton_python().is_file() and (vton_weights() / "model.safetensors").is_file()

VIEWING_MODES = {
    "original": {
        "id": "original",
        "label": "Mode A — Original Product",
        "description": "Exact uploaded or imported product photograph and extracted crops; no generative modification.",
        "ai_generated": False,
    },
    "3d": {
        "id": "3d",
        "label": "Mode B — Interactive 3D Human Avatar",
        "description": "3D avatar with adjustable measurements, 12 fabric presets, 15 regional drapes, and 360° lighting.",
        "ai_generated": False,
    },
    "ai_model": {
        "id": "ai_model",
        "label": "Mode C — AI Fashion Model Photograph",
        "description": "AI try-on on a neutral adult fashion model photograph (non-saree base to prevent garment contamination).",
        "ai_generated": True,
    },
    "personal_vton": {
        "id": "personal_vton",
        "label": "Mode D — Personal Photograph Virtual Try-On",
        "description": "AI try-on on your own uploaded photograph with explicit consent; processed privately.",
        "ai_generated": True,
    },
}


def validate_person_photo(im: Image.Image) -> dict:
    """Validate framing, blur, lighting, person count, and full-body coverage for Mode D VTON."""
    rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    h, w = rgb.shape[:2]
    guide = (
        "For full saree try-on, upload a well-lit, full-body standing photograph "
        "of one person with visible shoulders, waist, and feet."
    )
    if w > h * 1.05:
        raise ValueError(f"Use a vertical/portrait full-body photograph. {guide}")

    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    blur_var = float(cv.Laplacian(gray, cv.CV_32F).var())
    if blur_var < 35.0:
        raise ValueError(f"Photograph is too blurry (sharpness={blur_var:.1f}). {guide}")

    mean_l = float(gray.mean())
    if mean_l < 42.0:
        raise ValueError(f"Photograph is too dark (brightness={mean_l:.1f}). {guide}")
    if mean_l > 245.0:
        raise ValueError(f"Photograph is overexposed (brightness={mean_l:.1f}). {guide}")

    # Face-only check via OpenCV Haar cascade
    cascade = Path(cv.data.haarcascades) / "haarcascade_frontalface_default.xml"
    if cascade.is_file():
        faces = cv.CascadeClassifier(str(cascade)).detectMultiScale(
            gray, scaleFactor=1.15, minNeighbors=5, minSize=(32, 32)
        )
        if len(faces) > 1:
            raise ValueError(f"Multiple people detected ({len(faces)} faces). {guide}")
        if len(faces) == 1:
            _, _, _, fh = faces[0]
            if fh / max(1, h) > 0.28:
                raise ValueError(f"Face-only or close-up crop detected. {guide}")

    # Full-body person count & coverage check via YOLO if available
    weights = segmentation.weight_path("DHAAGA_YOLO_WEIGHTS", segmentation.YOLO_DEFAULTS)
    if weights:
        try:
            from . import vision

            small = vision.scaled(im, 640)
            device = "cuda" if segmentation.cuda_info()["available"] else "cpu"
            res = segmentation._yolo(str(weights)).predict(
                np.array(small), conf=0.45, device=device, verbose=False
            )[0]
            names = res.names or {}
            persons = [
                box
                for box in (res.boxes or [])
                if str(names.get(int(box.cls[0]), "")).lower() == "person"
            ]
            if len(persons) > 1:
                raise ValueError(f"Multiple people detected ({len(persons)}). {guide}")
            if len(persons) == 1:
                x1, y1, x2, y2 = map(float, persons[0].xyxy[0])
                ph = (y2 - y1) / max(1, small.height)
                y2_frac = y2 / max(1, small.height)
                if ph < 0.55 or y2_frac < 0.72:
                    raise ValueError(f"Missing lower body/feet in framing. {guide}")
        except ValueError:
            raise
        except Exception:
            pass

    # Optional MediaPipe Pose landmark check for shoulders, hips, and ankles
    try:
        import mediapipe as mp  # type: ignore

        mp_pose = getattr(getattr(mp, "solutions", None), "pose", None)
        if mp_pose is not None:
            with mp_pose.Pose(static_image_mode=True, min_detection_confidence=0.45) as pose:
                res_pose = pose.process(rgb)
            if res_pose and res_pose.pose_landmarks:
                lm = res_pose.pose_landmarks.landmark
                vis = lambda idx: float(lm[idx].visibility) > 0.35
                has_shoulders = vis(11) or vis(12)
                has_hips = vis(23) or vis(24)
                has_ankles = vis(27) or vis(28)
                if not (has_shoulders and has_hips and has_ankles):
                    raise ValueError(
                        f"Shoulders, waist/hips, and feet must all be visible. {guide}"
                    )
    except ValueError:
        raise
    except Exception:
        pass

    return {
        "valid": True,
        "width": w,
        "height": h,
        "sharpness": round(blur_var, 1),
        "brightness": round(mean_l, 1),
    }


def neutral_model_photo() -> Path | None:
    """Return a neutral, non-saree adult model photo (never the crimson demonstration mannequin)."""
    raw = os.getenv("DHAAGA_MODEL_PHOTO", "").strip()
    if raw:
        p = Path(raw).expanduser().resolve()
        if p.is_file():
            return p
    candidate = ROOT / "samples" / "Model_Neutral.png"
    return candidate if candidate.is_file() else None

def _providers() -> list[dict]:
    return [
        {
            "id": "fashn_vton_1_5",
            "name": "FASHN VTON v1.5",
            "source": "https://github.com/fashn-AI/fashn-vton-1.5",
            "license": "Apache-2.0 (model); fashn-human-parser inherits NVIDIA SegFormer NSCL (non-commercial research only)",
            "commercial_permitted": False,
            "download_gb": 1.94,
            "vram_gb_fp16": 8.0,
            "saree_notes": "Runs locally in isolated .venv-vton on E:. Full pipeline restricted to research/evaluation due to fashn-human-parser SegFormer backbone.",
            "installed": fashn_installed(),
        },
        {
            "id": "catvton",
            "name": "CatVTON",
            "source": "https://github.com/Zheng-Chong/CatVTON",
            "license": "CC BY-NC-SA 4.0 (non-commercial research only)",
            "commercial_permitted": False,
            "download_gb": 12.0,
            "vram_gb_fp16": 8.0,
            "saree_notes": "Standard VTON models are trained on tops/dresses and can struggle with 5.5m pleated saree drapes and pallu folds.",
            "installed": False,
        },
        {
            "id": "idm_vton",
            "name": "IDM-VTON",
            "source": "https://github.com/yisol/IDM-VTON",
            "license": "CC BY-NC-SA 4.0 (non-commercial research only)",
            "commercial_permitted": False,
            "download_gb": 18.0,
            "vram_gb_fp16": 12.0,
            "saree_notes": "High detail on upper garments; requires explicit non-commercial compliance and struggles with full-length saree pleats.",
            "installed": False,
        },
    ]


def status() -> dict:
    providers = _providers()
    return {
        "modes": list(VIEWING_MODES.values()),
        "providers": providers,
        "configured": any(p["installed"] for p in providers),
        "vram": gpu.vram_info(),
        "consent_required": True,
    }


def run_vton(
    uid: str,
    consent: bool = False,
    provider: str = "fashn_vton_1_5",
    person_path: Path | None = None,
    category: str = "one-pieces",
    mode: str = "ai_model",
    quality: str = "standard",
    pose: str = "front",
) -> dict:
    """Consent-gated AI Virtual Try-On entrypoint; runs FASHN VTON v1.5 in isolated .venv-vton."""
    if not consent:
        raise PermissionError("Explicit user consent is required before running AI virtual try-on.")
    providers = _providers()
    chosen = next((p for p in providers if p["id"] == provider), None)
    if not chosen:
        raise ValueError("Unknown AI virtual try-on provider.")
    if not chosen["installed"]:
        raise NotImplementedError(
            f"{chosen['name']} weights are not installed in this local bundle ({chosen['license']}). "
            "Use Mode A (Original Product) or Mode B (Interactive 3D)."
        )
    # Prevent simultaneous GPU loading of local Ollama LLM and FASHN VTON on 12 GB VRAM
    from . import llm_assistant
    llm_assistant.unload_ollama_if_running()
    if category not in ("tops", "bottoms", "one-pieces"):
        category = "one-pieces"

    doc = store.read(uid)
    item_dir = store.directory(uid)
    garment_path = item_dir / ("original." + doc["ext"])
    if not garment_path.is_file():
        garment_path = item_dir / "full.png"

    temp_garment = None
    with Image.open(garment_path) as gim:
        in_cls = classify.classify_input(gim, doc.get("layout", "auto"))
    if in_cls["recommended_pipeline"] == "mode_b_draped_ref" and doc["parts"]["body"]["box"]:
        draped_im = drape_ref.render_isolated_drape_reference(doc, item_dir, style="nivi")
        tmp_dir = gpu.cache_dir() / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        temp_garment = tmp_dir / f"draped_ref_{uid}.png"
        draped_im.save(temp_garment, "PNG")
        garment_path = temp_garment

    if mode == "personal_vton":
        if not person_path or not person_path.is_file():
            raise ValueError("Upload a personal photograph for Mode D virtual try-on.")
        with Image.open(person_path) as pim:
            validate_person_photo(pim)
        person_img = person_path
    else:
        person_img = person_path if (person_path and person_path.is_file()) else neutral_model_photo()
        if not person_img:
            raise ValueError("No neutral fashion model photograph is available. Upload a person photograph.")
        with Image.open(person_img) as pim:
            validate_person_photo(pim)

    flat_warning = (
        "Flat-lay unstitched sarees may render as a dress/kurta in general VTON models; use Mode B 3D for accurate saree draping."
        if doc.get("layout") == "flat"
        else ""
    )
    out_name = f"vton_{chosen['id']}_{int(time.time())}.png"
    out_path = item_dir / out_name

    # Free main-process GPU caches before launching VTON subprocess.
    gpu.unload_all()

    runner = (
        "import json, time, torch; from PIL import Image; "
        "from fashn_vton import TryOnPipeline; "
        f"t0=time.perf_counter(); "
        f"pipe=TryOnPipeline(weights_dir={str(vton_weights())!r}); "
        f"p=Image.open({str(person_img)!r}).convert('RGB'); "
        f"g=Image.open({str(garment_path)!r}).convert('RGB'); "
        f"res=pipe(person_image=p, garment_image=g, category={category!r}); "
        f"res.images[0].save({str(out_path)!r}); "
        "peak=int(torch.cuda.max_memory_allocated()//1048576) if torch.cuda.is_available() else 0; "
        "print(json.dumps({'seconds': round(time.perf_counter()-t0, 2), 'peak_vram_mb': peak}))"
    )
    env = os.environ.copy()
    cache = gpu.cache_dir()
    env["HF_HOME"] = str(cache / "huggingface")
    env["TORCH_HOME"] = str(cache / "torch")
    env["TEMP"] = str(cache / "tmp")
    env["TMP"] = str(cache / "tmp")
    proc = subprocess.run(
        [str(vton_python()), "-c", runner],
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    if temp_garment and temp_garment.is_file():
        try:
            temp_garment.unlink()
        except OSError:
            pass
    if proc.returncode != 0:
        raise RuntimeError(f"VTON inference failed: {proc.stderr[-400:]}")
    stats = json.loads(proc.stdout.strip().splitlines()[-1])
    target_size = OUTPUT_PRESETS.get(quality, NATIVE_RESOLUTION)
    upscaled = False
    if target_size != NATIVE_RESOLUTION and out_path.is_file():
        with Image.open(out_path) as out_im:
            if out_im.size != target_size:
                out_im.resize(target_size, Image.Resampling.LANCZOS).save(out_path, "PNG")
                upscaled = True
    return {
        "id": uid,
        "provider": chosen["id"],
        "mode": mode,
        "pose": pose,
        "pose_note": "2D AI try-on preserves the reference photograph pose; use Mode B 3D for arbitrary angles.",
        "quality": quality if quality in OUTPUT_PRESETS else "standard",
        "target_size": list(target_size),
        "upscaled": upscaled,
        "ai_generated": True,
        "research_only": True,
        "kurta_risk": doc.get("layout") == "flat" and temp_garment is None,
        "warning": flat_warning if temp_garment is None else "",
        "label": f"AI-generated preview ({chosen['name']} — local research only)",
        "file": out_name,
        "image_url": f"/api/photos/{uid}/vton/{out_name}",
        **stats,
    }


OUTPUT_PRESETS: dict[str, tuple[int, int]] = {
    "standard": (576, 768),
    "high": (768, 1024),
    "hd": (1080, 1440),
}
NATIVE_RESOLUTION = (576, 768)
_JOB_LOCK = threading.Lock()


def _jobs_path() -> Path:
    store.DATA.mkdir(parents=True, exist_ok=True)
    return store.DATA / "vton_jobs.json"


def _load_jobs() -> list[dict]:
    p = _jobs_path()
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def _save_jobs(jobs: list[dict]) -> None:
    _jobs_path().write_text(json.dumps(jobs[-50:], indent=2), encoding="utf-8")


def enqueue_job(
    uid: str,
    mode: str = "ai_model",
    provider: str = "fashn_vton_1_5",
    quality: str = "standard",
    category: str = "one-pieces",
) -> dict:
    """Create or deduplicate a VTON processing job with stage tracking."""
    size = OUTPUT_PRESETS.get(quality, NATIVE_RESOLUTION)
    dedup_key = f"{uid}:{mode}:{provider}:{quality}:{category}"
    with _JOB_LOCK:
        jobs = _load_jobs()
        for existing in reversed(jobs):
            if existing.get("dedup_key") == dedup_key and existing.get("status") in ("queued", "running"):
                return {**existing, "deduplicated": True}
        job = {
            "job_id": f"vton_{uuid.uuid4().hex[:10]}",
            "dedup_key": dedup_key,
            "uid": uid,
            "mode": mode,
            "provider": provider,
            "quality": quality,
            "target_size": list(size),
            "upscaled": size != NATIVE_RESOLUTION,
            "category": category,
            "status": "queued",
            "stage": "waiting_in_queue",
            "created_at": round(time.time(), 3),
            "updated_at": round(time.time(), 3),
            "error": None,
        }
        jobs.append(job)
        _save_jobs(jobs)
        return job


def list_jobs(uid: str | None = None) -> list[dict]:
    with _JOB_LOCK:
        jobs = _load_jobs()
    if uid:
        return [j for j in jobs if j.get("uid") == uid]
    return jobs


def cancel_job(job_id: str) -> dict | None:
    with _JOB_LOCK:
        jobs = _load_jobs()
        for j in jobs:
            if j.get("job_id") == job_id:
                if j.get("status") in ("queued", "running"):
                    j["status"] = "cancelled"
                    j["stage"] = "cancelled_by_user"
                    j["updated_at"] = round(time.time(), 3)
                    _save_jobs(jobs)
                return j
    return None


def retry_job(job_id: str) -> dict | None:
    with _JOB_LOCK:
        jobs = _load_jobs()
        for j in jobs:
            if j.get("job_id") == job_id:
                j["status"] = "queued"
                j["stage"] = "requeued"
                j["error"] = None
                j["updated_at"] = round(time.time(), 3)
                _save_jobs(jobs)
                return j
    return None
