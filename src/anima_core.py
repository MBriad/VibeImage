"""Anima Hybrid prompt core distilled from ComfyUI-NewBie-LLM-Formatter.

Pure standard-library compiler/validator for AniLab:
- Enforces the two-layer format: single-line Hard Tags + blank line + Natural Language.
- Orders tags: [quality/meta/year/safety] -> [count] -> [character] -> [series] -> [@artist] -> [details].
- Culls out-of-frame tags by framing (close_up / upper_body / cowboy_shot / full_body).
- Flags framing/direction conflicts (e.g., looking_right while subject is on the right facing a lamp on the left).
- Flags dim lighting / backlight silhouette risks and recommends tag counts.
- Builds native ComfyUI API graphs for Anima Turbo (10 steps, CFG 1.0) or Base (30 steps, CFG 4.0) with optional LoRAs.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

DEFAULT_QUALITY_TAGS = [
    "masterpiece",
    "very aesthetic",
    "best quality",
    "score_9",
    "score_8",
    "highres",
    "absurdres",
    "newest",
    "year 2025",
    "safe",
]

DEFAULT_NEGATIVE_SHORT = (
    "worst quality, low quality, score_1, score_2, score_3, artist name, "
    "watermark, blurry, jpeg artifacts, bad anatomy, bad hands, deformed ear, missing earlobe, "
    "harsh shadow line, sharp diagonal shadow, shadow band across face"
)

DEFAULT_NEGATIVE_FULL = (
    "worst quality, low quality, score_1, score_2, score_3, artist name,\n"
    "This image suffers from low resolution and poor quality, appearing pixelated, blurry, and full of compression or jpeg artifacts.\n"
    "The anatomy is incorrect, featuring bad proportions, bad perspective, and ugly, deformed body parts such as bad hands, bad feet, "
    "deformed ears, missing earlobe, fused ear, fused or missing fingers, extra limbs, and twisted deformities. "
    "The image contains four fingers, six fingers, four toes, six toes.\n"
    "This image has harsh straight shadow lines, a sharp diagonal shadow band or spotlight slash across the head and face, "
    "gobo or window-frame shadows, and an abrupt vertical wall edge right behind the character.\n"
    "This image contains watermarks, signatures, logos, or censorship bars like mosaics."
)

# Exact native weight presets
PROFILES: dict[str, dict[str, Any]] = {
    "turbo": {
        "unet_name": "anima-turbo-v1.2b.safetensors",
        "clip_name": "qwen_3_06b_base.safetensors",
        "vae_name": "qwen_image_vae.safetensors",
        "steps": 10,
        "cfg": 1.0,
        "sampler_name": "euler",
        "scheduler": "simple",
    },
    "base": {
        "unet_name": "anima-base-v1.0.safetensors",
        "clip_name": "qwen_3_06b_base.safetensors",
        "vae_name": "qwen_image_vae.safetensors",
        "steps": 30,
        "cfg": 4.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",  # Verified native in ComfyUI v0.18.0 (upstream 'smooth' requires FLS_SamplerV4)
    },
    "aesthetic": {
        "unet_name": "anima-aesthetic-v1.1.safetensors",
        "clip_name": "qwen_3_06b_base.safetensors",
        "vae_name": "qwen_image_vae.safetensors",
        "steps": 30,
        "cfg": 4.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    },
}

FRAMING_RULES: dict[str, dict[str, Any]] = {
    "extreme_close_up": {
        "tag": "extreme close-up",
        "banned": {
            "skirt", "pleated skirt", "pants", "shorts", "jeans", "dress", "coat", "jacket",
            "shirt", "lower body", "thighs", "legs", "knees", "socks", "thighhighs", "stockings",
            "pantyhose", "shoes", "boots", "heels", "loafers", "sneakers", "feet", "full body",
            "cowboy shot", "upper body", "close-up", "standing", "walking", "running", "sitting",
        },
    },
    "head_only": {
        "tag": "head only",
        "banned": {
            "skirt", "pleated skirt", "pants", "shorts", "jeans", "dress", "coat", "jacket",
            "shirt", "lower body", "thighs", "legs", "knees", "socks", "thighhighs", "stockings",
            "pantyhose", "shoes", "boots", "heels", "loafers", "sneakers", "feet", "full body",
            "cowboy shot", "upper body", "close-up", "extreme close-up", "standing", "walking", "running", "sitting",
        },
    },
    "close_up": {
        "tag": "close-up",
        "banned": {
            "skirt", "pleated skirt", "pants", "shorts", "jeans", "dress", "lower body",
            "thighs", "legs", "knees", "socks", "thighhighs", "stockings", "pantyhose",
            "shoes", "boots", "heels", "loafers", "sneakers", "feet", "full body", "cowboy shot",
            "upper body", "standing", "walking", "running", "sitting",
        },
    },
    "upper_body": {
        "tag": "upper body",
        "banned": {
            "skirt", "pleated skirt", "pants", "shorts", "jeans", "lower body",
            "thighs", "legs", "knees", "socks", "thighhighs", "stockings", "pantyhose",
            "shoes", "boots", "heels", "loafers", "sneakers", "feet", "full body", "cowboy shot",
            "close-up",
        },
    },
    "cowboy_shot": {
        "tag": "cowboy shot",
        "banned": {
            "socks", "thighhighs", "stockings", "pantyhose", "shoes", "boots", "heels",
            "loafers", "sneakers", "feet", "full body", "close-up", "upper body",
        },
    },
    "full_body": {
        "tag": "full body",
        "banned": {"close-up", "extreme close-up", "head only", "upper body", "cowboy shot"},
    },
    "wide_shot": {
        "tag": "wide shot",
        "banned": {"close-up", "extreme close-up", "head only"},
    },
}

# Verified camera/composition tag catalog from BV18kKR69Eks (Anima V1 tutorial, ASR-corrected)
CAMERA_CATALOG: dict[str, list[str]] = {
    "vertical": [
        "from above", "from directly above", "bird's-eye view", "high angle",
        "from below", "from directly below", "low angle",
    ],
    "horizontal": ["profile", "from behind", "looking back"],
    "special": ["dynamic angle", "dutch angle", "foreshortening", "fisheye"],
}

TARGET_TAG_RANGES: dict[str, tuple[int, int]] = {
    "simple": (16, 30),
    "standard": (22, 38),
    "complex": (30, 48),
}

_FRAMING_ALIASES = {
    "extreme close-up": "extreme_close_up",
    "extreme_close_up": "extreme_close_up",
    "head only": "head_only",
    "head_only": "head_only",
    "close-up": "close_up",
    "close_up": "close_up",
    "closeup": "close_up",
    "upper body": "upper_body",
    "upper_body": "upper_body",
    "cowboy shot": "cowboy_shot",
    "cowboy_shot": "cowboy_shot",
    "full body": "full_body",
    "full_body": "full_body",
    "wide shot": "wide_shot",
    "wide_shot": "wide_shot",
}


def _norm(tag: str) -> str:
    """Normalize a tag for matching while preserving original spelling in output."""
    t = tag.strip().lower()
    t = re.sub(r"^\((.+?)(?::[\d.]+)?\)$", r"\1", t)
    t = t.replace("_", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _dedupe(tags: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in tags:
        clean = raw.strip()
        if not clean:
            continue
        key = _norm(clean)
        if key not in seen:
            seen.add(key)
            out.append(clean)
    return out


def _matches_banned(tag: str, banned: set[str]) -> bool:
    normed = _norm(tag)
    if normed in banned:
        return True
    # Catch compound garment/footwear tags such as "black boots", "white skirt", "red thighhighs"
    tokens = set(normed.split())
    return any(b in tokens for b in banned if " " not in b)


def compile_anima_hybrid(draft: dict[str, Any]) -> dict[str, Any]:
    """Compile and validate an Anima Hybrid draft.

    Expected draft keys:
      - framing: close_up | upper_body | cowboy_shot | full_body
      - quality: list[str] (optional; defaults to DEFAULT_QUALITY_TAGS)
      - count: list[str] (e.g., ["1girl", "solo"])
      - characters: list[str] (optional)
      - series: list[str] (optional)
      - artists: list[str] (optional; auto-prefixes "@" if missing)
      - details: list[str] (appearance, clothing, pose, concise scene anchors)
      - natural_language: str (2-3 crisp sentences for framing, space, lighting, color)
      - complexity: simple | standard | complex (optional; default standard)
      - profile: base | aesthetic | turbo (optional; default base)
      - negative: str (optional)
    """
    framing_raw = str(draft.get("framing", "upper_body")).strip().lower()
    if framing_raw not in _FRAMING_ALIASES:
        raise ValueError(f"Unsupported framing: {framing_raw!r}")
    framing = _FRAMING_ALIASES[framing_raw]
    complexity = str(draft.get("complexity", "standard")).strip().lower()
    if complexity not in TARGET_TAG_RANGES:
        raise ValueError(f"Unsupported complexity: {complexity!r}")
    profile_name = str(draft.get("profile", "base")).strip().lower()
    if profile_name not in PROFILES:
        raise ValueError(f"Unsupported profile: {profile_name!r}")

    quality = draft.get("quality")
    quality_tags = list(DEFAULT_QUALITY_TAGS) if quality is None else list(quality)
    count_tags = list(draft.get("count", []))
    character_tags = list(draft.get("characters", []))
    series_tags = list(draft.get("series", []))
    artist_tags = []
    for raw_artist in draft.get("artists", []):
        a = raw_artist.strip()
        if not a:
            continue
        if a.startswith("@") or (a.startswith("(") and "@" in a):
            artist_tags.append(a)
        else:
            artist_tags.append(f"@{a}")
    detail_tags = list(draft.get("details", []))

    framing_tag = FRAMING_RULES[framing]["tag"]
    banned = FRAMING_RULES[framing]["banned"]

    culled_tags: list[str] = []
    kept_details: list[str] = []
    for t in detail_tags:
        if _matches_banned(t, banned):
            culled_tags.append(t.strip())
        else:
            kept_details.append(t.strip())

    # Assemble in canonical upstream order:
    # [quality/meta/year/safety] -> [count] -> [character] -> [series] -> [@artist] -> [details + framing]
    ordered = _dedupe(
        quality_tags
        + count_tags
        + character_tags
        + series_tags
        + artist_tags
        + kept_details
        + [framing_tag]
    )

    nl = re.sub(r"\s+", " ", str(draft.get("natural_language", "")).strip())
    if not nl:
        raise ValueError("natural_language must be nonempty")

    warnings: list[str] = []

    # 1. Tag count target guidance
    lo, hi = TARGET_TAG_RANGES[complexity]
    if len(ordered) < lo or len(ordered) > hi:
        warnings.append(f"Tag count {len(ordered)} is outside target range {lo}-{hi} for '{complexity}' scenes.")

    # 2. Direction vs. layout conflict check (learned from our T4 rain swordswoman run!)
    #    Check sentence 1 (which anchors the primary subject position in Anima Hybrid).
    nl_low = nl.lower()
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", nl) if s.strip()]
    first_sent = sentences[0].lower() if sentences else nl_low
    rest_text = " ".join(sentences[1:]).lower() if len(sentences) > 1 else nl_low
    norm_tags = {_norm(t) for t in ordered}
    if "looking right" in norm_tags:
        subj_on_right = bool(re.search(r"\b(on the right|right[- ]center|right side)\b", first_sent))
        anchor_on_left = bool(re.search(r"\bleft\b", first_sent + " " + rest_text))
        if subj_on_right and anchor_on_left:
            warnings.append(
                "Direction risk: 'looking right' paired with subject on the right and an anchor on the left often pulls gaze left. "
                "Place the subject on the left-center side and the anchor on the right."
            )
    if "looking left" in norm_tags:
        subj_on_left = bool(re.search(r"\b(on the left|left[- ]center|left side)\b", first_sent))
        anchor_on_right = bool(re.search(r"\bright\b", first_sent + " " + rest_text))
        if subj_on_left and anchor_on_right:
            warnings.append(
                "Direction risk: 'looking left' paired with subject on the left and an anchor on the right often pulls gaze right."
            )

    # 3. Dim lighting / backlight silhouette check
    if "dim lighting" in norm_tags and "silhouette" not in norm_tags:
        if not any(k in nl_low for k in ("key light", "well-exposed", "visible facial", "illuminat", "rim light")):
            warnings.append("Exposure warning: 'dim lighting' without an explicit subject light source may crush facial detail.")

    # 4. Negative prompt effectiveness check on Turbo CFG=1.0
    negative = str(draft.get("negative") or (DEFAULT_NEGATIVE_SHORT if profile_name == "turbo" else DEFAULT_NEGATIVE_FULL))
    if profile_name == "turbo" and negative.strip():
        warnings.append("Turbo uses CFG=1.0, so negative prompts have minimal effect; switch to profile='base' (CFG=4.0) for full negative guidance.")

    # 5. Sentence count check for Natural Language
    if complexity == "simple" and len(sentences) > 4:
        warnings.append(f"Natural language has {len(sentences)} sentences; upstream recommends 2-3 for simple scenes.")

    # 6. Camera/composition guards distilled from BV18kKR69Eks (Anima V1 tutorial)
    if "from behind" in norm_tags and "looking back" not in norm_tags:
        face_hits = [t for t in ordered if re.search(r"\b(eyes?|smile|smiling|blush|expression|frown|open mouth|looking at viewer)\b", _norm(t))]
        if face_hits:
            warnings.append(
                f"Back-view risk: 'from behind' without 'looking back' conflicts with face/eye tags {face_hits}; "
                "remove them (including eye tags when using a character LoRA) so the character does not turn around."
            )
    if "fisheye" in norm_tags:
        warnings.append("Lens caution: 'fisheye' often causes perspective distortion on Anima; use sparingly.")
    if "bird's-eye view" in norm_tags and len(ordered) < 18:
        warnings.append("Composition hint: 'bird's-eye view' works best when paired with explicit scene/environment tags.")
    if "wide shot" in norm_tags and framing != "wide_shot":
        warnings.append("Note: 'wide shot' shrinks the character to emphasize environment—keep it aligned with your chosen framing.")

    positive_prompt = ", ".join(ordered) + "\n\n" + nl
    return {
        "format": "anilab.anima.hybrid.v1",
        "profile": profile_name,
        "framing": framing,
        "tag_count": len(ordered),
        "hard_tags": ordered,
        "culled_tags": culled_tags,
        "natural_language": nl,
        "positive_prompt": positive_prompt,
        "negative_prompt": negative,
        "warnings": warnings,
    }


def build_comfy_graph(
    compiled: dict[str, Any],
    *,
    width: int = 768,
    height: int = 1024,
    seed: int = 142857,
    steps: int | None = None,
    cfg: float | None = None,
    sampler_name: str | None = None,
    scheduler: str | None = None,
    loras: list[tuple[str, float]] | None = None,
    filename_prefix: str | None = None,
) -> dict[str, Any]:
    """Build a native ComfyUI API graph matching AniLab's verified Anima setup."""
    if width <= 0 or height <= 0 or width % 16 != 0 or height % 16 != 0:
        raise ValueError("width and height must be positive multiples of 16")
    prof = PROFILES[compiled["profile"]]
    graph: dict[str, Any] = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": prof["unet_name"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": prof["clip_name"], "type": "stable_diffusion", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": prof["vae_name"]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": compiled["positive_prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": compiled["negative_prompt"], "clip": ["2", 0]}},
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
    }
    model_ref: list[Any] = ["1", 0]
    next_id = 10
    for lora_name, strength in loras or []:
        nid = str(next_id)
        next_id += 1
        graph[nid] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {"model": model_ref, "lora_name": lora_name, "strength_model": float(strength)},
        }
        model_ref = [nid, 0]

    graph["7"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": model_ref,
            "positive": ["4", 0],
            "negative": ["5", 0],
            "latent_image": ["6", 0],
            "seed": int(seed),
            "steps": int(steps if steps is not None else prof["steps"]),
            "cfg": float(cfg if cfg is not None else prof["cfg"]),
            "sampler_name": sampler_name or prof["sampler_name"],
            "scheduler": scheduler or prof["scheduler"],
            "denoise": 1.0,
        },
    }
    graph["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}}
    graph["9"] = {
        "class_type": "SaveImage",
        "inputs": {
            "filename_prefix": filename_prefix or f"anilab_anima_{compiled['profile']}_{seed}",
            "images": ["8", 0],
        },
    }
    return graph


def demo_rain_draft(profile: str = "base") -> dict[str, Any]:
    """Rain swordswoman demo revised from critique: cohesive white street lamp + clean natural ear anatomy."""
    return {
        "profile": profile,
        "complexity": "standard",
        "framing": "upper_body",
        "count": ["1girl", "solo"],
        "artists": ["(@mishima kurone:1.2)", "(@dairi:0.7)"],
        "details": [
            "silver hair",
            "wet hair",
            "hair sidelocks",
            "blue eyes",
            "visible ear",
            "distinct earlobe",
            "small stud earring",
            "black coat",
            "wet clothes",
            "rain",
            "water drops",
            "city lights",
            "tokyo",
            "night",
            "profile",
            "looking right",
            "focused expression",
        ],
        "natural_language": (
            "An upper-body side profile of an adult swordswoman stands in an open rainy Tokyo street, occupying about two-thirds of the frame height on the left-center side and gazing calmly toward the right edge, "
            "with damp slender sidelocks framing her temple and cheek just in front of her ear while leaving her naturally proportioned ear, clearly shaped earlobe, and tiny stud earring unobstructed. "
            "She is visibly rain-soaked: darkened clumps of wet silver hair cling slightly to her forehead and neck, glistening raindrops bead on her eyelashes, cheek, jaw, and dangling hair tips, and water droplets darken and gleam across her black coat collar and shoulder. "
            "Her face and hair receive soft, diffused, evenly wrapped warm lighting with smooth gradual falloff—no harsh shadow band or sharp light cut across her head, and gentle cool ambient fill keeps her back hair and ear naturally readable. "
            "Further back on the right side in the distance sits a small, subdued, softly glowing white street lamp—strictly dimmer than her face and softened by rain haze—while open rain-slicked Tokyo storefronts recede into cool blue shadows and muted pale bokeh lights."
        ),
    }


ARTISTS_FILE = Path(__file__).resolve().parent.parent / "data" / "anima_artists.json"


def load_artists(path: Path = ARTISTS_FILE) -> list[dict[str, str]]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("artists", []))


def resolve_artist_tag(name: str, path: Path = ARTISTS_FILE) -> str:
    key = name.strip().lstrip("@").lower()
    for item in load_artists(path):
        if item["id"].lower() == key or item["tag"].lstrip("@").lower() == key:
            return item["tag"]
    return name if name.strip().startswith("@") else f"@{name.strip()}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Anima Hybrid prompt compiler & ComfyUI API graph builder")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("artists", help="List saved artist presets from anima_artists.json")

    p_demo = sub.add_parser("demo", help="Print the compiled fixed-direction rain swordswoman prompt")
    p_demo.add_argument("--profile", choices=list(PROFILES), default="base")
    p_demo.add_argument("--artist", action="append", default=[], help="Artist preset id or @tag (repeatable)")
    p_demo.add_argument("--export-api", type=Path, help="Optional path to write ComfyUI API JSON")
    p_demo.add_argument("--seed", type=int, default=142857)

    p_build = sub.add_parser("build", help="Compile a draft JSON file and optionally export ComfyUI API JSON")
    p_build.add_argument("draft", type=Path)
    p_build.add_argument("--artist", action="append", default=[], help="Extra artist preset id or @tag (repeatable)")
    p_build.add_argument("--export-api", type=Path)
    p_build.add_argument("--seed", type=int, default=142857)
    p_build.add_argument("--width", type=int, default=768)
    p_build.add_argument("--height", type=int, default=1024)

    args = parser.parse_args(argv)
    if args.cmd == "artists":
        items = load_artists()
        print(f"Saved artists ({len(items)}):")
        for i, a in enumerate(items, 1):
            print(f"  {i:02d}. {a['id']:20s} -> {a['tag']:30s} ({a['posts']})")
        return 0
    if args.cmd == "demo":
        draft = demo_rain_draft(args.profile)
        if args.artist:
            draft["artists"] = [resolve_artist_tag(a) for a in args.artist]
        compiled = compile_anima_hybrid(draft)
        width, height = 768, 1024
    else:
        raw = json.loads(args.draft.read_text(encoding="utf-8"))
        if args.artist:
            raw["artists"] = list(raw.get("artists", [])) + [resolve_artist_tag(a) for a in args.artist]
        compiled = compile_anima_hybrid(raw)
        width, height = args.width, args.height

    print(f"Profile: {compiled['profile']} | Framing: {compiled['framing']} | Tags: {compiled['tag_count']}")
    if compiled["culled_tags"]:
        print("Culled out-of-frame tags:", ", ".join(compiled["culled_tags"]))
    for w in compiled["warnings"]:
        print("WARN:", w)
    print("\n--- Positive Prompt ---\n" + compiled["positive_prompt"])

    if args.export_api:
        graph = build_comfy_graph(compiled, width=width, height=height, seed=args.seed)
        args.export_api.parent.mkdir(parents=True, exist_ok=True)
        args.export_api.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nExported ComfyUI API JSON -> {args.export_api}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
