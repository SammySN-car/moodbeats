"""Decompose a user prompt into a structured search plan.

Raw prompts like "rainy night vibes" lose nuance when embedded directly, so Ollama turns them
into a HyDE (hypothetical document) description plus mood, tempo and energy constraints and
keywords. Without Ollama a plan is built from the prompt's own words."""

import hashlib
import json
import logging
import re
import time

from ml.ollama_client import generate_json

logger = logging.getLogger(__name__)

DEFAULT_PLAN = {
    "hyde_description": "",
    "mood": None,
    "tempo_range": [0, 200],
    "energy_range": [0.0, 1.0],
    "keywords": [],
}

MOOD_MAP = {
    "happy": "euphoric",
    "joyful": "euphoric",
    "upbeat": "euphoric",
    "cheerful": "euphoric",
    "fun": "euphoric",
    "party": "euphoric",
    "dance": "euphoric",
    "euphoric": "euphoric",
    "bright": "euphoric",
    "sunny": "euphoric",
    "feel-good": "euphoric",
    "feel good": "euphoric",
    "summer": "euphoric",
    "pop": "euphoric",
    "sad": "sad",
    "melancholic": "sad",
    "melancholy": "sad",
    "sorrowful": "sad",
    "heartbroken": "sad",
    "depressing": "sad",
    "dark": "sad",
    "gloomy": "sad",
    "somber": "sad",
    "bittersweet": "sad",
    "nostalgic": "sad",
    "emo": "sad",
    "emotional": "sad",
    "tearful": "sad",
    "lonely": "sad",
    "energetic": "energetic",
    "aggressive": "energetic",
    "intense": "energetic",
    "hard": "energetic",
    "powerful": "energetic",
    "explosive": "energetic",
    "hype": "energetic",
    "banger": "energetic",
    "pump": "energetic",
    "drill": "energetic",
    "phonk": "energetic",
    "drift": "energetic",
    "workout": "energetic",
    "gym": "energetic",
    "festival": "energetic",
    "rave": "energetic",
    "edm": "energetic",
    "dubstep": "energetic",
    "bass": "energetic",
    "distortion": "energetic",
    "metal": "energetic",
    "boss fight": "energetic",
    "chill": "chill",
    "calm": "chill",
    "relaxed": "chill",
    "mellow": "chill",
    "lo-fi": "chill",
    "lofi": "chill",
    "study": "chill",
    "ambient": "chill",
    "atmospheric": "chill",
    "dreamy": "chill",
    "soft": "chill",
    "gentle": "chill",
    "peaceful": "chill",
    "serene": "chill",
    "cozy": "chill",
    "rainy": "chill",
    "night": "chill",
    "late night": "chill",
    "driving": "chill",
    "romantic": "chill",
    "love": "chill",
    "intimate": "chill",
    "sensual": "chill",
    "passionate": "chill",
    "tender": "chill",
    "sweet": "chill",
    "dinner": "chill",
    "wedding": "chill",
}


def _mentions(text: str, keyword: str) -> bool:
    """Whether text contains keyword as a word (plural and -ed/-ing/-y forms included).

    Plain substring tests matched inside other words: "cry" in "crystal", "fun" in "funeral",
    "rave" in "brave", "bass" in "ambassador"."""
    return re.search(rf"\b{re.escape(keyword)}(?:s|es|ed|ing|y)?\b", text) is not None


def normalize_mood(raw_mood) -> str | None:
    """Map a raw mood string to one of our canonical moods (None for anything unrecognised)."""
    if not isinstance(raw_mood, str) or not raw_mood.strip():
        return None
    mood_lower = raw_mood.lower().strip()
    if mood_lower in MOOD_MAP:
        return MOOD_MAP[mood_lower]
    for key, val in MOOD_MAP.items():
        if _mentions(mood_lower, key):
            return val
    return None


# When Ollama returns the wrong mood, these rules override it.
# This handles the KV-cache poisoning bug where Ollama reuses
# the previous query's mood for a completely different query.

OVERRIDE_RULES = [
    # (keywords_in_prompt, correct_mood)
    # Order matters: more specific rules first
    # Energetic overrides (highest priority for party/workout)
    (["phonk", "drift", "gym", "workout", "metal", "dubstep", "drill", "bass", "boss"], "energetic"),
    (["edm", "festival", "rave", "hype", "banger"], "energetic"),
    # Euphoric overrides
    (["party", "dance", "fun", "upbeat", "summer", "pop", "summer party", "dance pop"], "euphoric"),
    # Romantic overrides (before chill, so "romantic dinner" stays romantic)
    (["romantic", "love song", "dinner", "wedding", "date night", "candlelit"], "chill"),
    # Sad overrides
    (["sad", "heartbreak", "loss", "cry", "crying", "tears", "lonely", "breakup"], "sad"),
    # Chill overrides (only if no romantic keywords present)
    (["lo-fi", "lofi", "study", "ambient", "sleep", "relax", "calm"], "chill"),
]


def _override_mood_from_keywords(user_prompt: str, ollama_mood: str) -> str:
    """
    Check if keywords in the user prompt contradict Ollama's mood.
    If so, override with the correct mood.
    This fixes the KV-cache poisoning bug.
    """
    prompt_lower = user_prompt.lower()

    for keywords, correct_mood in OVERRIDE_RULES:
        for kw in keywords:
            if _mentions(prompt_lower, kw) and ollama_mood != correct_mood:
                logger.info("Keyword %r overrides mood %r -> %r", kw, ollama_mood, correct_mood)
                return correct_mood

    return ollama_mood


def _detect_stale_response(plan: dict, user_prompt: str) -> bool:
    """
    Detect if Ollama returned a stale/cached response from a previous query.
    Returns True if the response looks wrong for this query.
    """
    hyde = plan["hyde_description"].lower()
    prompt_lower = user_prompt.lower()

    # Check 1: If HyDE contains words that contradict the prompt
    # e.g., "romantic" in HyDE but "party" in prompt
    romantic_words = ["romantic", "tender", "ballad", "candlelit", "intimate", "wedding"]
    party_words = ["party", "dance", "summer", "upbeat", "fun", "banger"]

    has_romantic_hyde = any(_mentions(hyde, w) for w in romantic_words)
    has_party_prompt = any(_mentions(prompt_lower, w) for w in party_words)

    if has_romantic_hyde and has_party_prompt:
        logger.info("Stale planner response: romantic HyDE for party prompt")
        return True

    # Check 2: If mood is romantic but prompt has energetic/happy keywords
    mood = plan.get("mood", "")
    energetic_kw = ["phonk", "drift", "gym", "workout", "edm", "festival", "metal"]
    happy_kw = ["party", "dance", "fun", "summer", "pop"]

    if mood == "romantic" and any(_mentions(prompt_lower, w) for w in energetic_kw + happy_kw):
        logger.info("Stale planner response: romantic mood for energetic/happy prompt")
        return True

    return False


def _clean_range(raw, default: list, upper: float) -> list:
    """Two ascending numbers within [0, upper]; the default for anything else.

    The model answers with nulls, strings, reversed pairs and percentages ([70, 100] for energy).
    Unchecked, these raised TypeError in the metadata filter and failed the whole request."""
    if not isinstance(raw, list | tuple) or len(raw) != 2:
        return list(default)
    try:
        low, high = sorted(float(v) for v in raw)
    except (TypeError, ValueError):
        return list(default)
    if low != low or high != high:  # NaN
        return list(default)
    if upper == 1.0 and 1.0 < high <= 100.0:
        low, high = low / 100.0, high / 100.0
    return [max(0.0, min(upper, low)), max(0.0, min(upper, high))]


def _validate_plan(plan, fallback: dict) -> dict:
    """Coerce the model's plan to the expected types, using fallback's values for bad fields."""
    if not isinstance(plan, dict):
        return dict(fallback)
    hyde = plan.get("hyde_description")
    keywords = plan.get("keywords")
    return {
        "hyde_description": hyde.strip() if isinstance(hyde, str) else fallback["hyde_description"],
        "mood": normalize_mood(plan.get("mood")) or fallback["mood"],
        "tempo_range": _clean_range(plan.get("tempo_range"), fallback["tempo_range"], 250.0),
        "energy_range": _clean_range(plan.get("energy_range"), fallback["energy_range"], 1.0),
        "keywords": [k for k in keywords if isinstance(k, str)] if isinstance(keywords, list) else fallback["keywords"],
    }


def decompose_query(user_prompt: str) -> dict:
    """
    Use Ollama to decompose a user prompt into a structured search plan.
    Falls back to DEFAULT_PLAN if Ollama is unavailable.
    """
    # Random padding to break KV-cache (unique per call)
    _nonce = hashlib.md5(f"{user_prompt}_{time.time_ns()}".encode()).hexdigest()[:8]

    planner_prompt = f"""You are a music search planner. Analyze the user's request and decompose it into a structured search plan.
NONCE: {_nonce}

User request: "{user_prompt}"

Analyze the request and return a JSON object with these fields:
{{
  "hyde_description": "A detailed 2-3 sentence description of an ideal track matching this vibe. Write it as if describing a real song - include mood, tempo feel, instrumentation, atmosphere. This will be used for semantic similarity search.",
  "mood": "one of: euphoric, sad, energetic, chill, or null if unclear",
  "tempo_range": [min_bpm, max_bpm],
  "energy_range": [min_energy, max_energy],
  "keywords": ["keyword1", "keyword2", "keyword3"]
}}

Rules for mood:
- MUST be one of exactly: euphoric, sad, energetic, chill, or null
- "phonk", "drift", "gym", "workout", "EDM", "festival", "metal", "bass", "drill" = energetic
- "lo-fi", "study", "rainy", "night", "ambient", "dreamy" = chill
- "party", "dance", "fun", "upbeat", "summer", "pop" = euphoric
- "love", "romantic", "dinner", "wedding" = chill
- "sad", "heartbreak", "loss", "emo", "emotional" = sad

Rules for hyde_description:
- CRITICAL: This MUST match the user's request. Do NOT reuse descriptions from other queries.
- Write it as a music journalist describing a real track
- Include specific musical qualities (tempo feel, instruments, atmosphere)
- For lo-fi/study: "A soft lo-fi beat with vinyl crackle, mellow piano chords, slow tempo, perfect for focused studying"
- For romantic: "A tender acoustic ballad with gentle fingerpicked guitar, warm vocals, intimate atmosphere for a candlelit dinner"
- For phonk/gym: "A driving phonk track with heavy 808 cowbells, distorted bass, aggressive tempo around 130 BPM"
- For sad: "A melancholic piano ballad with reverb-drenched vocals, slow tempo, emotional atmosphere"
- For party: "An upbeat pop anthem with catchy hooks, bright synths, danceable groove, summer vibes"

Rules for tempo_range and energy_range:
- "gym", "workout", "festival", "EDM" -> tempo_range: [120, 160], energy_range: [0.7, 1.0]
- "chill", "study", "lo-fi", "ambient" -> tempo_range: [70, 110], energy_range: [0.2, 0.7]
- "romantic", "dinner" -> tempo_range: [60, 100], energy_range: [0.2, 0.6]
- "sad", "emotional" -> tempo_range: [60, 110], energy_range: [0.2, 0.7]
- "party", "pop" -> tempo_range: [100, 140], energy_range: [0.6, 1.0]

Respond in valid JSON ONLY."""

    try:
        raw_response = generate_json(
            planner_prompt,
            # repeat_penalty discourages the model from replaying a previous query's output
            {"num_predict": 500, "temperature": 0.5, "repeat_penalty": 1.2},
        )
        if raw_response is not None:
            validated_plan = _validate_plan(json.loads(raw_response), DEFAULT_PLAN)

            # Ollama's KV cache can replay the previous query's plan: retry once, hotter.
            if _detect_stale_response(validated_plan, user_prompt):
                try:
                    _nonce2 = hashlib.md5(f"{user_prompt}_{time.time_ns()}_retry".encode()).hexdigest()[:8]
                    retry_prompt = planner_prompt.replace(_nonce, _nonce2)
                    raw2 = generate_json(retry_prompt, {"num_predict": 500, "temperature": 0.6, "repeat_penalty": 1.5})
                    if raw2 is not None:
                        validated_plan = _validate_plan(json.loads(raw2), validated_plan)
                except Exception:
                    logger.warning("Planner retry failed", exc_info=True)

            validated_plan["mood"] = _override_mood_from_keywords(user_prompt, validated_plan["mood"])

            # If mood was overridden, fix HyDE if it contradicts the new mood
            hyde_lower = validated_plan["hyde_description"].lower()
            corrected_mood = validated_plan["mood"]
            if corrected_mood == "euphoric" and any(
                _mentions(hyde_lower, w) for w in ["romantic", "tender", "ballad", "candlelit", "intimate"]
            ):
                validated_plan["hyde_description"] = (
                    "An upbeat pop anthem with catchy hooks, bright synths, danceable groove for: " + user_prompt
                )
            elif corrected_mood == "energetic" and any(
                _mentions(hyde_lower, w) for w in ["romantic", "tender", "ballad", "soft", "mellow"]
            ):
                validated_plan["hyde_description"] = (
                    "A high-energy track with driving beats, powerful bass, intense atmosphere for: " + user_prompt
                )
            elif corrected_mood == "sad" and any(
                _mentions(hyde_lower, w) for w in ["upbeat", "dance", "party", "fun", "bright"]
            ):
                validated_plan["hyde_description"] = (
                    "A melancholic song with emotional vocals, slow tempo, minor key, introspective atmosphere for: "
                    + user_prompt
                )

            return validated_plan

    except Exception:
        logger.warning("Ollama planner call failed, using a plan built from the prompt", exc_info=True)

    words = [w for w in re.sub(r"[^\w\s]", "", user_prompt).split() if len(w) > 2]

    fallback_mood = None
    for word in words:
        if word.lower() in MOOD_MAP:
            fallback_mood = MOOD_MAP[word.lower()]
            break

    fallback_mood = _override_mood_from_keywords(user_prompt, fallback_mood)

    fallback = dict(DEFAULT_PLAN)
    fallback["hyde_description"] = f"A track that matches the vibe: {user_prompt}"
    fallback["keywords"] = words[:5]
    fallback["mood"] = fallback_mood

    return fallback
