"""CPU-only deterministic edits composited through a selection mask."""

import re

import cv2 as cv
import numpy as np

from studio.design import masks

OPERATIONS = frozenset({"recolour", "brightness", "contrast", "saturate", "sharpen", "blur"})
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _number(value, name, low, high, default):
    if value is None:
        return float(default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number.")
    value = float(value)
    if not np.isfinite(value) or value < low or value > high:
        raise ValueError(f"{name} must be between {low} and {high}.")
    return value


def _tint(value):
    if value is None:
        return None
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise ValueError("Tint must be a six-digit hex colour such as #8B1E3F.")
    return np.array([int(value[i : i + 2], 16) for i in (1, 3, 5)], np.float32)


def edit_rgb(base_rgb, mask, operation, params=None, feather=0):
    params = params if isinstance(params, dict) else {}
    if operation not in OPERATIONS:
        raise ValueError("Choose a supported offline edit operation.")
    base = np.asarray(base_rgb.convert("RGB"), dtype=np.uint8)
    binary = (np.asarray(mask) > 0).astype(np.uint8)
    src = base.astype(np.float32)
    used = {}

    if operation == "recolour":
        hue = _number(params.get("hue"), "hue", -180, 180, 0)
        strength = _number(params.get("strength"), "strength", 0, 1, 0.75)
        tint = _tint(params.get("tint"))
        preserve_zari = bool(params.get("preserve_zari", True))
        if hue == 0 and tint is None:
            raise ValueError("Provide a hue shift or a tint colour.")
        # Perceptual CIE L*a*b* recolouring: preserves L* (wrinkles, shadows, weave highlights).
        lab = cv.cvtColor(base, cv.COLOR_RGB2Lab).astype(np.float32)
        if tint is not None:
            target_rgb = np.uint8([[tint]])
            target_lab = cv.cvtColor(target_rgb, cv.COLOR_RGB2Lab).astype(np.float32)[0, 0]
            new_ab = lab.copy()
            new_ab[:, :, 1] = lab[:, :, 1] * (1.0 - strength) + target_lab[1] * strength
            new_ab[:, :, 2] = lab[:, :, 2] * (1.0 - strength) + target_lab[2] * strength
            out = cv.cvtColor(np.clip(new_ab, 0, 255).astype(np.uint8), cv.COLOR_Lab2RGB).astype(np.float32)
        else:
            out = src.copy()
        if hue:
            hsv = cv.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv.COLOR_RGB2HSV).astype(np.float32)
            hsv[:, :, 0] = (hsv[:, :, 0] + hue / 2.0) % 180
            out = cv.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv.COLOR_HSV2RGB).astype(np.float32)
        if preserve_zari:
            # Protect bright warm metallic/zari threads (high L* + warm yellow/gold b* > a*) from flat tinting.
            a_ch = lab[:, :, 1] - 128.0
            b_ch = lab[:, :, 2] - 128.0
            zari_likeness = np.clip((lab[:, :, 0] - 135.0) / 70.0, 0.0, 1.0) * np.clip((b_ch - 14.0) / 30.0, 0.0, 1.0) * np.clip(1.0 - np.maximum(0.0, a_ch - 25.0) / 40.0, 0.0, 1.0)
            out = out * (1.0 - zari_likeness[:, :, None] * 0.85) + src * (zari_likeness[:, :, None] * 0.85)
        used = {"hue": hue, "strength": strength, "tint": params.get("tint"), "preserve_zari": preserve_zari}
    elif operation == "brightness":
        factor = _number(params.get("factor"), "factor", 0.4, 1.8, 1.15)
        out = np.clip(src * factor, 0, 255)
        used = {"factor": factor}
    elif operation == "contrast":
        factor = _number(params.get("factor"), "factor", 0.4, 1.8, 1.2)
        out = np.clip((src - 128.0) * factor + 128.0, 0, 255)
        used = {"factor": factor}
    elif operation == "saturate":
        factor = _number(params.get("factor"), "factor", 0, 2, 1.3)
        hsv = cv.cvtColor(base, cv.COLOR_RGB2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * factor, 0, 255)
        out = cv.cvtColor(hsv.astype(np.uint8), cv.COLOR_HSV2RGB).astype(np.float32)
        used = {"factor": factor}
    elif operation == "sharpen":
        strength = _number(params.get("strength"), "strength", 0, 2, 0.6)
        soft = cv.GaussianBlur(base, (0, 0), 1.2).astype(np.float32)
        out = np.clip(src * (1 + strength) - soft * strength, 0, 255)
        used = {"strength": strength}
    else:
        radius = _number(params.get("radius"), "radius", 1, 25, 3)
        k = 2 * int(round(radius)) + 1
        out = cv.GaussianBlur(base, (k, k), 0).astype(np.float32)
        used = {"radius": radius}

    alpha = masks.feather_alpha(binary, feather)
    result = np.clip(src * (1 - alpha[:, :, None]) + out * alpha[:, :, None], 0, 255).astype(np.uint8)
    result[binary == 0] = base[binary == 0]
    changed = int(np.any(result != base, axis=2).sum())
    used["operation"] = operation
    used["feather"] = int(round(_number(feather, "feather", 0, masks.MAX_FEATHER, 0)))
    return result, used, changed
