import os
import sys
import chromadb

script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
storage_path = os.path.join(project_root, "kiki_db_storage")

print(f"Connecting to ChromaDB at: {storage_path}")
client = chromadb.PersistentClient(path=storage_path)
collection = client.get_or_create_collection(name="welfare_data")

results = collection.get()
ids = results.get("ids", [])
documents = results.get("documents", [])
metadatas = results.get("metadatas", [])

print(f"Total documents in ChromaDB: {len(ids)}")
for idx in range(min(50, len(ids))):
    doc_id = ids[idx]
    doc = documents[idx]
    meta = metadatas[idx] if metadatas else None
    print(f"- ID: {doc_id}, Meta: {meta}")
    print(f"  Content: {doc[:150]}")
