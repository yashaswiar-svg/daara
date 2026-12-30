"""15 researched regional saree draping styles with cultural metadata and geometry transforms."""

import numpy as np

CULTURAL_DRAPES = {
    "nivi": {
        "name": "Nivi",
        "region": "Andhra Pradesh / Pan-Indian",
        "shoulder": "left",
        "pallu_direction": "back",
        "pleat_style": "Center-front waist pleats tucked at navel",
        "fabric_length_m": 5.5,
        "source_reference": "The Sari Series — Nivi Drape (Border&Fall)",
        "base_geometry": "nivi",
    },
    "seedha": {
        "name": "Gujarati · Seedha palla",
        "region": "Gujarat / Rajasthan",
        "shoulder": "right",
        "pallu_direction": "front",
        "pleat_style": "Center-front pleats with back-to-front right-shoulder pallu",
        "fabric_length_m": 5.5,
        "source_reference": "Google Arts & Culture — Seedha Palla from Gujarat",
        "base_geometry": "seedha",
    },
    "atpoure": {
        "name": "Bengali · Atpoure-inspired",
        "region": "West Bengal",
        "shoulder": "left",
        "pallu_direction": "front_fan",
        "pleat_style": "Box-pleated skirt with dual-shoulder wrap and front fan",
        "fabric_length_m": 5.5,
        "source_reference": "The Sari Series — Atpoure Drape, West Bengal",
        "base_geometry": "atpoure",
    },
    "nauvari": {
        "name": "Maharashtrian · Nauvari-inspired",
        "region": "Maharashtra",
        "shoulder": "left",
        "pallu_direction": "back_diagonal",
        "pleat_style": "Nine-yard-inspired trouser pleats with diagonal sash",
        "fabric_length_m": 8.2,
        "source_reference": "The Sari Series — Nauvari / Kashta Drape, Maharashtra",
        "base_geometry": "nauvari",
    },
    "madisar": {
        "name": "Tamil Madisar",
        "region": "Tamil Nadu",
        "shoulder": "right",
        "pallu_direction": "front_tuck",
        "pleat_style": "Nine-yard bifurcated wrap with back-tucked hem",
        "fabric_length_m": 8.2,
        "source_reference": "The Sari Series — Madisar Drape, Tamil Nadu",
        "base_geometry": "nauvari",
        "shift_x": 0.015,
    },
    "coorgi": {
        "name": "Kodagu · Coorgi",
        "region": "Karnataka (Kodagu)",
        "shoulder": "left",
        "pallu_direction": "front_pinned",
        "pleat_style": "Pleats tucked at the back waist; pallu pinned over left shoulder",
        "fabric_length_m": 5.5,
        "source_reference": "The Sari Series — Coorgi Drape, Karnataka",
        "base_geometry": "atpoure",
        "shift_z": 0.012,
    },
    "mekhela": {
        "name": "Assamese Mekhela Chador",
        "region": "Assam",
        "shoulder": "left",
        "pallu_direction": "diagonal_chador",
        "pleat_style": "Two-piece cylindrical lower wrap with diagonal upper chador",
        "fabric_length_m": 5.5,
        "source_reference": "The Sari Series — Mekhela Chador, Assam",
        "base_geometry": "nivi",
        "shift_z": -0.008,
    },
    "kunbi": {
        "name": "Goan Kunbi",
        "region": "Goa",
        "shoulder": "right",
        "pallu_direction": "knotted_shoulder",
        "pleat_style": "High-hem knee-length wrap with knotted shoulder",
        "fabric_length_m": 5.0,
        "source_reference": "The Sari Series — Kunbi Drape, Goa",
        "base_geometry": "seedha",
        "hem_lift": 0.09,
    },
    "dhoti_modern": {
        "name": "Modern Dhoti Drape",
        "region": "Contemporary Fusion",
        "shoulder": "left",
        "pallu_direction": "back",
        "pleat_style": "Central trouser-style dhoti pleats with sleek pallu",
        "fabric_length_m": 5.5,
        "source_reference": "Contemporary Indian Bridal & Runway Styling",
        "base_geometry": "nauvari",
        "hem_lift": 0.04,
    },
    "kappulu": {
        "name": "Andhra Kappulu",
        "region": "Andhra Pradesh",
        "shoulder": "right",
        "pallu_direction": "front_loop",
        "pleat_style": "Wide back-to-front waist pleats with right-shoulder loop",
        "fabric_length_m": 6.0,
        "source_reference": "The Sari Series — Kappulu Drape, Andhra Pradesh",
        "base_geometry": "seedha",
        "shift_x": -0.012,
    },
    "rajrani": {
        "name": "Rajasthani Rajrani",
        "region": "Rajasthan",
        "shoulder": "right",
        "pallu_direction": "front_spread",
        "pleat_style": "Wide pleated front fan showcase over right shoulder",
        "fabric_length_m": 5.5,
        "source_reference": "Traditional Rajputana & Marwari Draping",
        "base_geometry": "seedha",
        "shift_z": 0.016,
    },
    "surti": {
        "name": "Surti · Parsi",
        "region": "Gujarat / Maharashtra (Parsi)",
        "shoulder": "left",
        "pallu_direction": "front_border",
        "pleat_style": "Left-shoulder front-swept drape highlighting gara border",
        "fabric_length_m": 5.5,
        "source_reference": "Parsi Gara & Surti Draping Archive",
        "base_geometry": "atpoure",
        "shift_x": -0.01,
    },
    "mundum": {
        "name": "Kerala Mundum Neriyathum",
        "region": "Kerala",
        "shoulder": "left",
        "pallu_direction": "diagonal_neriyathu",
        "pleat_style": "Two-piece lower mundu with diagonal kasavu neriyathu",
        "fabric_length_m": 5.2,
        "source_reference": "The Sari Series — Mundum Neriyathum, Kerala",
        "base_geometry": "nivi",
        "shift_x": 0.008,
    },
    "santhali": {
        "name": "Santhali · Panchi Parhan",
        "region": "Jharkhand / Odisha / Bengal",
        "shoulder": "left",
        "pallu_direction": "front_wrap",
        "pleat_style": "Two-piece ankle-length wrap with distinct upper parhan",
        "fabric_length_m": 5.0,
        "source_reference": "The Sari Series — Santhali Drape",
        "base_geometry": "atpoure",
        "hem_lift": 0.03,
    },
    "pant_style": {
        "name": "Contemporary Pant-Style",
        "region": "Contemporary Urban",
        "shoulder": "left",
        "pallu_direction": "back_slim",
        "pleat_style": "Slim pleated front over tailored trousers",
        "fabric_length_m": 5.0,
        "source_reference": "Contemporary Saree-Over-Trouser Styling",
        "base_geometry": "nivi",
        "hem_lift": 0.05,
    },
}


def list_drapes() -> list[dict]:
    return [
        {"id": k, **{dk: dv for dk, dv in v.items() if dk not in ("base_geometry", "shift_x", "shift_z", "hem_lift")}}
        for k, v in CULTURAL_DRAPES.items()
    ]


def apply_regional_variation(arrays: dict, style: str) -> None:
    """Apply subtle regional hem/shoulder variation on top of base drape geometry."""
    meta = CULTURAL_DRAPES.get(style)
    if not meta:
        return
    hem_lift = float(meta.get("hem_lift", 0.0))
    shift_x = float(meta.get("shift_x", 0.0))
    shift_z = float(meta.get("shift_z", 0.0))
    if not (hem_lift or shift_x or shift_z):
        return
    for name in ("Body", "Wrap", "Pallu"):
        if name not in arrays:
            continue
        p, _, _ = arrays[name]
        if hem_lift and name == "Body":
            low = np.clip((0.55 - p[:, 1]) / 0.45, 0.0, 1.0)
            p[:, 1] += hem_lift * low
        if (shift_x or shift_z) and name == "Pallu":
            p[:, 0] += shift_x
            p[:, 2] += shift_z
