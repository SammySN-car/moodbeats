"""The real library RAG search with the transformer models replaced by deterministic stand-ins.

Needs torch and rank_bm25; skipped where they are not installed."""

import importlib.util
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("rank_bm25")

RAG_PATH = Path(__file__).resolve().parent.parent / "ml" / "rag_playlist_generator.py"
DIM = 8


def _vector(text: str) -> list[float]:
    generator = torch.Generator().manual_seed(sum(map(ord, text)))
    return torch.nn.functional.normalize(torch.randn(DIM, generator=generator), dim=0).tolist()


@pytest.fixture
def rag(monkeypatch):
    embedding = types.ModuleType("ml.embedding_service")
    embedding.get_device = lambda: torch.device("cpu")
    embedding.get_batch_embeddings_tensor = lambda texts: torch.tensor([_vector(t) for t in texts])
    embedding.neural_cross_rerank = lambda query, docs: [float(len(d) % 7) for d in docs]

    knowledge = types.ModuleType("ml.knowledge_service")
    knowledge.knowledge_service = SimpleNamespace(
        build_song_profile=lambda title, artist, **kwargs: f"Track: '{title}' by {artist}."
    )
    planner = types.ModuleType("ml.query_planner")
    planner.decompose_query = lambda prompt: {"hyde_description": "", "keywords": []}
    planner.normalize_mood = lambda mood: mood
    stubs = {
        "ml.embedding_service": embedding,
        "ml.faiss_service": SimpleNamespace(faiss_service=SimpleNamespace(is_loaded=False)),
        "ml.knowledge_service": knowledge,
        "ml.ollama_client": SimpleNamespace(generate_json=lambda *a, **k: None),
        "ml.query_planner": planner,
    }
    for name, module in stubs.items():
        monkeypatch.setitem(sys.modules, name, module)
    spec = importlib.util.spec_from_file_location("rag_under_test", RAG_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _songs(n):
    return [
        SimpleNamespace(
            id=i,
            title=f"Song {i}",
            artist=f"Artist {i % 5}",
            mood="chill",
            tempo=100.0,
            energy=0.5,
            danceability=0.5,
            valence=0.5,
            genre="pop",
            lyrics_sentiment=0.0,
            embedding=json.dumps(_vector(f"song-{i}")),
        )
        for i in range(n)
    ]


def test_library_search_returns_the_requested_number_of_songs(rag, monkeypatch):
    """MMR ignored the caller's top_k and always cut to settings.TOP_K (10)."""
    monkeypatch.setattr(rag.settings, "TOP_K", 10)
    plan = {"hyde_description": "", "keywords": [], "mood": None, "tempo_range": None, "energy_range": None}

    results = rag.pytorch_database_rag_search("rain", _songs(40), planner_plan=plan, top_k=15)

    assert len(results) == 15
    assert len({song.id for _, song in results}) == 15


def test_library_search_with_fewer_songs_than_requested(rag):
    plan = {"hyde_description": "", "keywords": [], "mood": None, "tempo_range": None, "energy_range": None}

    results = rag.pytorch_database_rag_search("rain", _songs(3), planner_plan=plan, top_k=10)

    assert sorted(song.id for _, song in results) == [0, 1, 2]
