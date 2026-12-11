from pathlib import Path
import chromadb

BASE_DIR = Path(__file__).resolve().parent.parent
RUNBOOKS_DIR = BASE_DIR / "data" / "runbooks"
CHROMA_DIR = BASE_DIR / "data" / "chroma_db"
COLLECTION_NAME = "it_runbooks"


def get_collection():
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return client.get_or_create_collection(name=COLLECTION_NAME)


def ingest_runbooks() -> int:
    collection = get_collection()
    files = sorted(RUNBOOKS_DIR.glob("*.md"))
    if not files:
        raise FileNotFoundError(f"No .md runbooks found in {RUNBOOKS_DIR}")

    ids, documents, metadatas = [], [], []
    for f in files:
        ids.append(f.stem)
        documents.append(f.read_text(encoding="utf-8"))
        metadatas.append({"filename": f.name})

    collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
    return len(ids)


def search_runbooks(query: str, n_results: int = 2) -> list[dict]:
    collection = get_collection()
    if collection.count() == 0:
        ingest_runbooks()

    results = collection.query(query_texts=[query], n_results=n_results)
    matches = []
    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        matches.append({
            "source": meta["filename"],
            "distance": round(dist, 4),
            "content": doc,
        })
    return matches


if __name__ == "__main__":
    count = ingest_runbooks()
    print(f"Indexed {count} runbooks into {CHROMA_DIR}\n")

    for test_query in [
        "ConnectionPoolExhausted max_connections=100 db-proxy",
        "TLS_CERT_EXPIRING SSL certificate expires in 48 hours",
    ]:
        print(f"Query: {test_query}")
        hits = search_runbooks(test_query, n_results=1)
        print(f"  -> Top match: {hits[0]['source']} (distance={hits[0]['distance']})\n")
