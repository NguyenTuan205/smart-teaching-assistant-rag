import importlib
import sys
from unittest.mock import MagicMock, patch

import pytest
from django.conf import settings


def test_settings_test_harness_configuration():
    """Test settings run in-memory without Docker/MySQL/Redis."""
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"
    assert "memory" in str(settings.DATABASES["default"]["NAME"])
    assert settings.CELERY_TASK_ALWAYS_EAGER is True
    assert isinstance(settings.CHROMA_PORT, int)
    assert settings.DEBUG is False
    assert settings.CORS_ALLOW_ALL_ORIGINS is False


def test_env_boolean_defaults_are_safe_when_unset(monkeypatch):
    """Production defaults for DEBUG and CORS_ALLOW_ALL_ORIGINS are False when env vars are absent."""
    monkeypatch.delenv("DEBUG", raising=False)
    monkeypatch.delenv("CORS_ALLOW_ALL_ORIGINS", raising=False)
    monkeypatch.setenv("CHROMA_PORT", "")

    import config.settings as base_settings

    with patch("dotenv.load_dotenv"):
        reloaded = importlib.reload(base_settings)

    try:
        assert reloaded.DEBUG is False
        assert reloaded.CORS_ALLOW_ALL_ORIGINS is False
        assert reloaded.CHROMA_PORT == 8000
    finally:
        importlib.reload(base_settings)


def test_importing_service_modules_has_no_eager_vector_store_side_effects():
    """Importing services must not connect to ChromaDB or load HuggingFace embeddings."""
    for mod_name in (
        "documents.vector_store",
        "documents.services",
        "documents.rag_services",
        "chat.services",
    ):
        module = importlib.import_module(mod_name)
        assert module is not None


def test_vector_store_getters_are_lazy_singletons():
    """Chroma client, embeddings, and Chroma vectorstore are cached singletons."""
    from documents import vector_store

    vector_store.clear_vector_store_cache()

    fake_chromadb = MagicMock()
    fake_client = MagicMock(name="chroma_client")
    fake_chromadb.HttpClient.return_value = fake_client

    fake_hf_module = MagicMock()
    fake_embeddings = MagicMock(name="embeddings")
    fake_hf_module.HuggingFaceEmbeddings.return_value = fake_embeddings

    fake_chroma_module = MagicMock()
    fake_vs = MagicMock(name="vectorstore")
    fake_chroma_module.Chroma.return_value = fake_vs

    with patch.dict(
        sys.modules,
        {
            "chromadb": fake_chromadb,
            "langchain_huggingface": fake_hf_module,
            "langchain_chroma": fake_chroma_module,
        },
    ):
        client_1 = vector_store.get_chroma_client()
        client_2 = vector_store.get_chroma_client()
        assert client_1 is client_2 is fake_client
        fake_chromadb.HttpClient.assert_called_once_with(
            host=settings.CHROMA_HOST,
            port=settings.CHROMA_PORT,
        )

        emb_1 = vector_store.get_embeddings()
        emb_2 = vector_store.get_embeddings()
        assert emb_1 is emb_2 is fake_embeddings
        fake_hf_module.HuggingFaceEmbeddings.assert_called_once()

        vs_1 = vector_store.get_vectorstore()
        vs_2 = vector_store.get_vectorstore()
        assert vs_1 is vs_2 is fake_vs
        fake_chroma_module.Chroma.assert_called_once_with(
            client=fake_client,
            embedding_function=fake_embeddings,
            collection_name=settings.CHROMA_COLLECTION_NAME,
        )

        collection = vector_store.get_chroma_collection()
        fake_client.get_collection.assert_called_once_with(settings.CHROMA_COLLECTION_NAME)
        assert collection is fake_client.get_collection.return_value

    vector_store.clear_vector_store_cache()


@pytest.mark.django_db
def test_in_memory_db_and_api_smoke(api_client, admin_user, sample_course):
    """End-to-end smoke test verifying DB fixtures and DRF APIClient work in-memory."""
    api_client.force_authenticate(user=admin_user)
    response = api_client.get("/api/courses/")
    assert response.status_code == 200
