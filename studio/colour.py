"""Colour-space conversions and CIEDE2000 perceptual colour accuracy metrics."""

import math

import cv2 as cv
import numpy as np
from PIL import Image


def srgb_to_linear(arr: np.ndarray) -> np.ndarray:
    """Convert normalized [0, 1] sRGB values to linear-light RGB."""
    x = np.clip(arr, 0.0, 1.0).astype(np.float64)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(arr: np.ndarray) -> np.ndarray:
    """Convert normalized [0, 1] linear-light RGB values to sRGB."""
    x = np.clip(arr, 0.0, 1.0).astype(np.float64)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * (x ** (1.0 / 2.4)) - 0.055)


def rgb_to_lab(rgb_u8: np.ndarray) -> np.ndarray:
    """Convert uint8 RGB image (H, W, 3) to float64 CIE L*a*b* (D65)."""
    bgr = cv.cvtColor(rgb_u8, cv.COLOR_RGB2BGR)
    lab = cv.cvtColor(bgr.astype(np.float32) / 255.0, cv.COLOR_BGR2Lab)
    return lab.astype(np.float64)


def ciede2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """Compute CIEDE2000 Delta E between two CIE L*a*b* arrays of shape (..., 3)."""
    L1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    L2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]

    C1 = np.hypot(a1, b1)
    C2 = np.hypot(a2, b2)
    C_bar = 0.5 * (C1 + C2)
    C_bar7 = C_bar**7
    G = 0.5 * (1.0 - np.sqrt(C_bar7 / (C_bar7 + 25.0**7 + 1e-12)))

    a1_p = (1.0 + G) * a1
    a2_p = (1.0 + G) * a2
    C1_p = np.hypot(a1_p, b1)
    C2_p = np.hypot(a2_p, b2)

    h1_p = np.degrees(np.arctan2(b1, a1_p)) % 360.0
    h2_p = np.degrees(np.arctan2(b2, a2_p)) % 360.0

    dL_p = L2 - L1
    dC_p = C2_p - C1_p

    dh_p = np.zeros_like(C1_p)
    nonzero = (C1_p * C2_p) > 1e-12
    diff = h2_p - h1_p
    dh_p = np.where(
        nonzero,
        np.where(np.abs(diff) <= 180.0, diff, np.where(diff > 180.0, diff - 360.0, diff + 360.0)),
        0.0,
    )
    dH_p = 2.0 * np.sqrt(np.maximum(0.0, C1_p * C2_p)) * np.sin(np.radians(0.5 * dh_p))

    L_bar_p = 0.5 * (L1 + L2)
    C_bar_p = 0.5 * (C1_p + C2_p)

    h_sum = h1_p + h2_p
    h_bar_p = np.where(
        ~nonzero,
        h_sum,
        np.where(
            np.abs(h1_p - h2_p) <= 180.0,
            0.5 * h_sum,
            np.where(h_sum < 360.0, 0.5 * (h_sum + 360.0), 0.5 * (h_sum - 360.0)),
        ),
    )

    T = (
        1.0
        - 0.17 * np.cos(np.radians(h_bar_p - 30.0))
        + 0.24 * np.cos(np.radians(2.0 * h_bar_p))
        + 0.32 * np.cos(np.radians(3.0 * h_bar_p + 6.0))
        - 0.20 * np.cos(np.radians(4.0 * h_bar_p - 63.0))
    )

    d_theta = 30.0 * np.exp(-(((h_bar_p - 275.0) / 25.0) ** 2))
    C_bar_p7 = C_bar_p**7
    R_C = 2.0 * np.sqrt(C_bar_p7 / (C_bar_p7 + 25.0**7 + 1e-12))

    L_term = (L_bar_p - 50.0) ** 2
    S_L = 1.0 + (0.015 * L_term) / np.sqrt(20.0 + L_term)
    S_C = 1.0 + 0.045 * C_bar_p
    S_H = 1.0 + 0.015 * C_bar_p * T
    R_T = -np.sin(np.radians(2.0 * d_theta)) * R_C

    de = np.sqrt(
        (dL_p / S_L) ** 2
        + (dC_p / S_C) ** 2
        + (dH_p / S_H) ** 2
        + R_T * (dC_p / S_C) * (dH_p / S_H)
    )
    return de


def compare_images_ciede2000(ref_im: Image.Image, test_im: Image.Image, sample_size: int = 128) -> dict:
    """Measure CIEDE2000 colour difference between a reference crop and a rendered/textured image."""
    a = np.asarray(ref_im.convert("RGB").resize((sample_size, sample_size), Image.Resampling.LANCZOS))
    b = np.asarray(test_im.convert("RGB").resize((sample_size, sample_size), Image.Resampling.LANCZOS))
    lab_a = rgb_to_lab(a)
    lab_b = rgb_to_lab(b)
    de = ciede2000(lab_a, lab_b)
    mean_lab_a = lab_a.mean(axis=(0, 1))
    mean_lab_b = lab_b.mean(axis=(0, 1))
    mean_de = float(ciede2000(mean_lab_a, mean_lab_b))
    return {
        "mean_delta_e_00": round(float(np.mean(de)), 3),
        "median_delta_e_00": round(float(np.median(de)), 3),
        "p95_delta_e_00": round(float(np.percentile(de, 95)), 3),
        "dominant_delta_e_00": round(mean_de, 3),
    }


def neutral_white_balance(im: Image.Image) -> Image.Image:
    """Preserve exact sRGB pixels; helper hook for controlled white-balance checks."""
    return im.convert("RGB")
