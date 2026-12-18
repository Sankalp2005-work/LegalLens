"""CPU embeddings using Chroma's checksum-verified MiniLM model."""

from functools import cached_property
from pathlib import Path
from typing import Protocol

from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2


class Embedder(Protocol):
    model_id: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class LocalEmbeddings:
    """Download weights on the first use. All inference runs locally."""

    model_id = "all-MiniLM-L6-v2-onnx"

    def __init__(self, cache: Path = Path(".local/models")) -> None:
        self.cache = cache

    @cached_property
    def _encoder(self) -> ONNXMiniLM_L6_V2:
        encoder = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
        encoder.DOWNLOAD_PATH = self.cache / encoder.MODEL_NAME
        return encoder

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not text.strip() for text in texts):
            raise ValueError("Cannot embed empty text")
        vectors = self._encoder(texts)
        # MiniLM silently truncates long inputs. Reject them before indexing a partial quote.
        if any(self._encoder.tokenizer.encode(text).overflowing for text in texts):
            raise ValueError("Passage exceeds the MiniLM token limit. Split it before indexing.")
        return [vector.tolist() for vector in vectors]
