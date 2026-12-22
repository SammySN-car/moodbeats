"""The real knowledge service (conftest mocks the ml package)."""

import importlib.util
from pathlib import Path

import pytest

SERVICE_PATH = Path(__file__).resolve().parent.parent / "ml" / "knowledge_service.py"


@pytest.fixture
def knowledge():
    spec = importlib.util.spec_from_file_location("knowledge_under_test", SERVICE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_genre_classifier_script_is_loaded_once(knowledge, monkeypatch):
    """A 100-track Spotify import executed scripts/genre_classifier.py 100 times."""
    loads = []
    real_spec = knowledge.importlib.util.spec_from_file_location

    def counting_spec(*args, **kwargs):
        loads.append(args[0])
        return real_spec(*args, **kwargs)

    monkeypatch.setattr(knowledge.importlib.util, "spec_from_file_location", counting_spec)
    knowledge._genre_classifier.cache_clear()
    features = {"tempo": 128.0, "energy": 0.8, "danceability": 0.7, "valence": 0.6, "acousticness": 0.1}

    genres = {knowledge.knowledge_service.classify_genre_from_features(features) for _ in range(5)}

    assert len(loads) == 1
    assert len(genres) == 1 and isinstance(genres.pop(), str)


def test_mood_classification_returns_a_canonical_mood(knowledge):
    mood, confidence, probabilities = knowledge.knowledge_service.classify_mood_from_features(
        {"tempo": 140.0, "energy": 0.95, "danceability": 0.6, "valence": 0.3}
    )

    assert mood in {"euphoric", "chill", "energetic", "sad"}
    assert 0.0 <= confidence <= 1.0
    assert sum(probabilities.values()) == pytest.approx(1.0, abs=1e-3)
