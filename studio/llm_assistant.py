"""Phase 15.4: Configurable Assistant Provider Router (Offline deterministic + optional Ollama / API)."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import httpx

from . import gpu, tools


def ollama_models_dir() -> Path:
    raw = os.getenv("OLLAMA_MODELS", "").strip()
    p = Path(raw).expanduser().resolve() if raw else (gpu.cache_dir() / "ollama")
    p.mkdir(parents=True, exist_ok=True)
    return p


MCP_TOOL_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "saree_library_lookup",
            "description": "Search the 30-variety Indian Saree Knowledge Library for weaves, regions, or fashion recommendations.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "region": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "parse_recolour_command",
            "description": "Create a selective saree recolouring plan (body, border, pallu, blouse, embroidery) preserving zari.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "studio_action",
            "description": "Execute a Dhaaga Studio UI action: view_3d, detail_pallu, detail_border, enhance_border, compare_designs, vton_model, vton_personal, restore_original, or analyse_product.",
            "parameters": {
                "type": "object",
                "properties": {
                    "intent": {
                        "type": "string",
                        "enum": [
                            "view_3d",
                            "detail_pallu",
                            "detail_border",
                            "enhance_border",
                            "compare_designs",
                            "vton_model",
                            "vton_personal",
                            "restore_original",
                            "analyse_product",
                        ],
                    },
                    "drape": {"type": "string"},
                },
                "required": ["intent"],
            },
        },
    },
]


def _ollama_url() -> str:
    return os.getenv("DHAAGA_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")


def _ollama_model() -> str:
    return os.getenv("DHAAGA_OLLAMA_MODEL", "").strip()


def _ollama_reachable() -> tuple[bool, list[str]]:
    try:
        r = httpx.get(f"{_ollama_url()}/api/tags", timeout=1.5)
        if r.status_code == 200:
            models = [m.get("name", "") for m in (r.json().get("models") or []) if m.get("name")]
            return True, models
    except Exception:
        pass
    return False, []


def status() -> dict:
    ollama_up, ollama_models = _ollama_reachable()
    models_dir = ollama_models_dir()
    e_free_gb = round(shutil.disk_usage(models_dir).free / (1024**3), 2)
    has_api = bool(os.getenv("OPENAI_API_KEY", "").strip() or os.getenv("GEMINI_API_KEY", "").strip())
    return {
        "default_provider": "offline",
        "ollama_models_dir": str(models_dir),
        "e_drive_free_gb": e_free_gb,
        "recommended_model": {
            "id": "qwen2.5:7b-instruct-q4_K_M",
            "license": "Apache-2.0",
            "source": "https://ollama.com/library/qwen2.5",
            "est_disk_gb": 4.7,
            "est_vram_gb": 5.2,
            "downloaded": any("qwen2.5" in m for m in ollama_models),
        },
        "providers": [
            {
                "id": "offline",
                "name": "Offline Deterministic Command Parser",
                "available": True,
                "local": True,
                "requires_consent": False,
                "engine": "deterministic_command_parser",
            },
            {
                "id": "ollama",
                "name": "Local Ollama LLM (Optional)",
                "available": ollama_up and bool(ollama_models or _ollama_model()),
                "reachable": ollama_up,
                "models": ollama_models,
                "local": True,
                "requires_consent": False,
            },
            {
                "id": "api",
                "name": "Authorised Cloud LLM API (Optional)",
                "available": has_api,
                "local": False,
                "requires_consent": True,
            },
        ],
    }


def unload_ollama_if_running() -> list[str]:
    """Unload any active Ollama models from VRAM before running heavy VTON GPU inference."""
    unloaded: list[str] = []
    try:
        r = httpx.get(f"{_ollama_url()}/api/ps", timeout=1.5)
        if r.status_code == 200:
            for m in r.json().get("models") or []:
                name = m.get("name")
                if name:
                    httpx.post(
                        f"{_ollama_url()}/api/generate",
                        json={"model": name, "keep_alive": 0, "prompt": ""},
                        timeout=3.0,
                    )
                    unloaded.append(name)
    except Exception:
        pass
    return unloaded


async def chat(uid: str, text: str, provider: str = "offline", consent: bool = False) -> dict:
    """Route assistant request to offline deterministic parser or optional configured LLM."""
    if provider == "api" and not consent:
        raise PermissionError("Explicit consent is required before sending assistant text to an external API.")
    if provider == "ollama":
        up, models = _ollama_reachable()
        model = _ollama_model() or (models[0] if models else "")
        if up and model:
            try:
                resp = httpx.post(
                    f"{_ollama_url()}/api/chat",
                    json={
                        "model": model,
                        "stream": False,
                        "tools": MCP_TOOL_SCHEMAS,
                        "messages": [
                            {
                                "role": "system",
                                "content": (
                                    "You are the Dhaaga Saree Studio assistant. Support English, Hindi, and Telugu queries concisely. "
                                    "Use tools when the user asks about saree varieties or recolouring."
                                ),
                            },
                            {"role": "user", "content": text},
                        ],
                    },
                    timeout=90.0,
                )
                if resp.status_code == 200:
                    mdata = resp.json().get("message") or {}
                    msg = (mdata.get("content") or "").strip()
                    tool_results = []
                    mapped_action = None
                    for tc in mdata.get("tool_calls") or []:
                        fn = (tc.get("function") or {}).get("name", "")
                        args = (tc.get("function") or {}).get("arguments") or {}
                        if isinstance(args, str):
                            try:
                                args = json.loads(args)
                            except Exception:
                                args = {}
                        if fn == "saree_library_lookup":
                            res_lib = tools.saree_library_lookup(**args)
                            tool_results.append({"tool": fn, "result": {"count": res_lib.get("count")}})
                            mapped_action = mapped_action or {"action": "library", "library": res_lib}
                        elif fn == "parse_recolour_command":
                            try:
                                plan = tools.parse_recolour_command(**args)
                                tool_results.append({"tool": fn, "result": plan})
                                mapped_action = {"action": "recolour", **plan}
                            except Exception:
                                pass
                        elif fn == "studio_action":
                            intent = str(args.get("intent", ""))
                            drape = str(args.get("drape", "nivi"))
                            intent_map = {
                                "view_3d": {"action": "stage", "part": "full", "drape": drape},
                                "detail_pallu": {"action": "detail", "part": "pallu", "clarity": False},
                                "detail_border": {"action": "detail", "part": "border", "clarity": False},
                                "enhance_border": {"action": "detail", "part": "border", "clarity": True},
                                "compare_designs": {"action": "compare"},
                                "vton_model": {"action": "vton_model", "mode": "ai_model", "requires_confirmation": True},
                                "vton_personal": {"action": "vton_personal", "mode": "personal_vton", "requires_confirmation": True},
                                "restore_original": {"action": "restore_original"},
                                "analyse_product": {"action": "detail", "part": "full", "clarity": False},
                            }
                            if intent in intent_map:
                                mapped_action = intent_map[intent]
                                tool_results.append({"tool": fn, "result": mapped_action})
                    try:
                        parsed = mapped_action or await tools.interpret(uid, text)
                    except ValueError:
                        parsed = {"action": "chat", "engine": "ollama_llm"}
                    return {
                        **parsed,
                        "llm_reply": msg,
                        "tool_calls": tool_results,
                        "provider": f"ollama:{model}",
                    }
            except Exception:
                pass
    res = await tools.interpret(uid, text)
    return {**res, "provider": "offline"}
