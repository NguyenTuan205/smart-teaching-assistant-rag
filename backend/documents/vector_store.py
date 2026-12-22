"""
Lazy singleton seam for ChromaDB client, HuggingFace embeddings, and LangChain Chroma vector store.

Keeping these imports and initializations lazy prevents network connections and
~470 MB model loads at module import time, and provides a single mocking seam for tests.
"""
from functools import lru_cache

from django.conf import settings

DEFAULT_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


@lru_cache(maxsize=1)
def get_chroma_client():
    import chromadb

    return chromadb.HttpClient(
        host=settings.CHROMA_HOST,
        port=settings.CHROMA_PORT,
    )


@lru_cache(maxsize=1)
def get_embeddings():
    from langchain_huggingface import HuggingFaceEmbeddings

    model_name = getattr(settings, "EMBEDDING_MODEL_NAME", DEFAULT_EMBEDDING_MODEL)
    return HuggingFaceEmbeddings(model_name=model_name)


@lru_cache(maxsize=1)
def get_vectorstore():
    from langchain_chroma import Chroma

    return Chroma(
        client=get_chroma_client(),
        embedding_function=get_embeddings(),
        collection_name=settings.CHROMA_COLLECTION_NAME,
    )


def clear_vector_store_cache():
    """Clear all cached vector store singletons (useful in test teardown)."""
    get_vectorstore.cache_clear()
    get_embeddings.cache_clear()
    get_chroma_client.cache_clear()
