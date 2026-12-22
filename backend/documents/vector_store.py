"""
Thread-safe lazy singleton seam for ChromaDB client, HuggingFace embeddings,
and LangChain Chroma vector store.

Keeping these imports and initializations lazy prevents network connections and
~470 MB model loads at module import time, prevents double-loading under Gunicorn
gthread concurrency (ADR-0001), and provides a single mocking seam for tests.
"""
import threading
from functools import lru_cache

from django.conf import settings

_init_lock = threading.Lock()


@lru_cache(maxsize=1)
def _create_chroma_client():
    import chromadb

    return chromadb.HttpClient(
        host=settings.CHROMA_HOST,
        port=settings.CHROMA_PORT,
    )


def get_chroma_client():
    with _init_lock:
        return _create_chroma_client()


@lru_cache(maxsize=1)
def _create_embeddings():
    from langchain_huggingface import HuggingFaceEmbeddings

    return HuggingFaceEmbeddings(model_name=settings.EMBEDDING_MODEL_NAME)


def get_embeddings():
    with _init_lock:
        return _create_embeddings()


@lru_cache(maxsize=1)
def _create_vectorstore():
    from langchain_chroma import Chroma

    return Chroma(
        client=_create_chroma_client(),
        embedding_function=_create_embeddings(),
        collection_name=settings.CHROMA_COLLECTION_NAME,
    )


def get_vectorstore():
    with _init_lock:
        return _create_vectorstore()


def get_chroma_collection():
    return get_chroma_client().get_collection(settings.CHROMA_COLLECTION_NAME)


def clear_vector_store_cache():
    """Clear all cached vector store singletons (useful in test teardown)."""
    with _init_lock:
        _create_vectorstore.cache_clear()
        _create_embeddings.cache_clear()
        _create_chroma_client.cache_clear()
