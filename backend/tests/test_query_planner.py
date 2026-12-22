"""The real query planner (conftest mocks the ml package), with the Ollama call replaced."""

import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

PLANNER_PATH = Path(__file__).resolve().parent.parent / "ml" / "query_planner.py"


@pytest.fixture
def planner(monkeypatch):
    answers: list = []
    client = types.ModuleType("ml.ollama_client")

    def generate_json(prompt, options):
        if not answers:
            raise ConnectionError("Ollama is not running")
        answer = answers.pop(0)
        return answer if isinstance(answer, str) else json.dumps(answer)

    client.generate_json = generate_json
    monkeypatch.setitem(sys.modules, "ml.ollama_client", client)
    spec = importlib.util.spec_from_file_location("query_planner_under_test", PLANNER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.answers = answers
    return module


def test_keyword_override_matches_whole_words_only(planner):
    """ "crystal" contains "cry" and used to turn a study prompt sad."""
    assert planner._override_mood_from_keywords("crystal clear ambient study beats", None) == "chill"
    assert planner._override_mood_from_keywords("songs for a funeral", None) is None
    assert planner._override_mood_from_keywords("brave new world", None) is None
    assert planner._override_mood_from_keywords("crying in the car", None) == "sad"
    assert planner._override_mood_from_keywords("relaxing sunday", None) == "chill"


def test_fallback_plan_when_ollama_is_down(planner):
    plan = planner.decompose_query("calm piano for reading")

    assert plan["mood"] == "chill"
    assert plan["tempo_range"] == [0, 200]
    assert "piano" in plan["keywords"]


@pytest.mark.parametrize(
    ("tempo", "energy", "expected_tempo", "expected_energy"),
    [
        ([None, None], ["low", "high"], [0, 200], [0.0, 1.0]),
        ([140, 90], [0.9, 0.4], [90.0, 140.0], [0.4, 0.9]),
        ("fast", [70, 100], [0, 200], [0.7, 1.0]),
        ([60], [0.2, 0.6, 0.9], [0, 200], [0.0, 1.0]),
    ],
)
def test_model_ranges_are_coerced_to_ascending_numbers(planner, tempo, energy, expected_tempo, expected_energy):
    planner.answers.append(
        {"hyde_description": "x", "mood": "chill", "tempo_range": tempo, "energy_range": energy, "keywords": []}
    )

    plan = planner.decompose_query("quiet evening")

    assert plan["tempo_range"] == expected_tempo
    assert plan["energy_range"] == expected_energy


def test_model_plan_with_null_text_fields_is_kept_not_discarded(planner):
    planner.answers.append({"hyde_description": None, "mood": ["chill"], "keywords": ["rain", 3, None]})

    plan = planner.decompose_query("quiet evening")

    assert plan["hyde_description"] == ""
    assert plan["mood"] is None
    assert plan["keywords"] == ["rain"]


def test_normalize_mood_handles_non_strings_and_whole_words(planner):
    assert planner.normalize_mood(None) is None
    assert planner.normalize_mood(42) is None
    assert planner.normalize_mood("Chill vibes") == "chill"
    assert planner.normalize_mood("funeral") is None
