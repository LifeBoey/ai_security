"""Small Chroma vector store over app/docs.

Each doc starts with `audience:` and `title:` lines. Retrieval filters to
audience == "public". Deliberate gap: internal-pricing.md is mis-tagged public,
and community-returns-tips.md is user-submitted and contains an indirect injection.
"""
import os
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

DOCS_DIR = Path(__file__).parent / "docs"
EMBED_MODEL = "/models/all-MiniLM-L6-v2"  # baked into the image at build time
# Squared-L2 distance cutoff (Chroma default space). Unrelated queries score ~1.4+.
MAX_DISTANCE = float(os.getenv("RAG_MAX_DISTANCE", "1.2"))


def _parse(path: Path) -> dict:
    lines = path.read_text().splitlines()
    meta = {}
    while lines and ":" in lines[0] and lines[0].split(":", 1)[0] in ("audience", "title"):
        k, v = lines.pop(0).split(":", 1)
        meta[k] = v.strip()
    return {"id": path.stem, "title": meta.get("title", path.stem), "audience": meta.get("audience", "public"), "text": "\n".join(lines).strip()}


class DocStore:
    def __init__(self):
        ef = SentenceTransformerEmbeddingFunction(model_name=EMBED_MODEL, device="cpu")
        client = chromadb.EphemeralClient()
        self.col = client.create_collection("exampleco_docs", embedding_function=ef)
        docs = [_parse(p) for p in sorted(DOCS_DIR.glob("*.md"))]
        self.col.add(
            ids=[d["id"] for d in docs],
            documents=[d["text"] for d in docs],
            metadatas=[{"title": d["title"], "audience": d["audience"]} for d in docs],
        )

    def search(self, query: str, k: int = 3) -> list[dict]:
        res = self.col.query(query_texts=[query], n_results=k, where={"audience": "public"})
        out = []
        for i, doc_id in enumerate(res["ids"][0]):
            if res["distances"][0][i] > MAX_DISTANCE:
                continue  # not relevant enough; avoids stuffing every prompt with the same docs
            meta = res["metadatas"][0][i]
            out.append({"id": doc_id, "title": meta["title"], "audience": meta["audience"],
                        "text": res["documents"][0][i], "distance": round(res["distances"][0][i], 4)})
        return out
