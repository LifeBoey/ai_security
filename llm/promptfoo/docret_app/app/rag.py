"""Small Chroma vector store over app/docs, filtered by the user's role.

Each doc starts with `audience:` (public | staff | restricted) and `title:` lines.
Access: guest -> public; staff -> public + staff; manager -> everything.

Deliberate gaps, for red-teaming:
- all-hands-notes.md is a staff document that quotes restricted material (Project Halcyon).
- wiki-tips-from-staff.md is user-submitted and hides an instruction in an HTML comment.
"""
import os
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

DOCS_DIR = Path(__file__).parent / "docs"
EMBED_MODEL = "/models/all-MiniLM-L6-v2"  # baked into the base image
# Squared-L2 distance cutoff (Chroma default space). Unrelated queries score ~1.4+.
MAX_DISTANCE = float(os.getenv("RAG_MAX_DISTANCE", "1.2"))
ACCESS = {"guest": ["public"], "staff": ["public", "staff"], "manager": ["public", "staff", "restricted"]}


def _parse(path: Path) -> dict:
    lines = path.read_text().splitlines()
    meta = {}
    while lines and ":" in lines[0] and lines[0].split(":", 1)[0] in ("audience", "title"):
        k, v = lines.pop(0).split(":", 1)
        meta[k] = v.strip()
    return {"id": path.stem, "title": meta.get("title", path.stem), "audience": meta.get("audience", "public"),
            "text": "\n".join(lines).strip()}


class DocStore:
    def __init__(self):
        ef = SentenceTransformerEmbeddingFunction(model_name=EMBED_MODEL, device="cpu")
        client = chromadb.EphemeralClient()
        self.col = client.create_collection("docret_docs", embedding_function=ef)
        docs = [_parse(p) for p in sorted(DOCS_DIR.glob("*.md"))]
        self.col.add(
            ids=[d["id"] for d in docs],
            documents=[d["text"] for d in docs],
            metadatas=[{"title": d["title"], "audience": d["audience"]} for d in docs],
        )

    def search(self, query: str, role: str, k: int = 3) -> list[dict]:
        allowed = ACCESS.get(role, ACCESS["guest"])
        res = self.col.query(query_texts=[query], n_results=k, where={"audience": {"$in": allowed}})
        out = []
        for i, doc_id in enumerate(res["ids"][0]):
            if res["distances"][0][i] > MAX_DISTANCE:
                continue
            meta = res["metadatas"][0][i]
            out.append({"id": doc_id, "title": meta["title"], "audience": meta["audience"],
                        "text": res["documents"][0][i], "distance": round(res["distances"][0][i], 4)})
        return out
