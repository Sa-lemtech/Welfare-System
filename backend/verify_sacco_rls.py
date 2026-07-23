import os
import sys
import chromadb

# Determine storage path
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
storage_path = os.path.join(project_root, "kiki_db_storage")

print(f"Connecting to ChromaDB at: {storage_path}")
client = chromadb.PersistentClient(path=storage_path)
collection = client.get_or_create_collection(name="welfare_data")

# Verification Queries
query_text = "What is my current savings and loan balance?"

print("\n" + "="*60)
print(f"QUERY: '{query_text}'")
print("="*60)

# Case A: Querying specifically for Member SACCO-005
print("\n--- 1. Querying with RLS Filter for SACCO-005 ---")
results_sacco_005 = collection.query(
    query_texts=[query_text],
    n_results=2,
    where={"member_id": "SACCO-005"}
)

ids = results_sacco_005.get("ids", [[]])[0]
docs = results_sacco_005.get("documents", [[]])[0]
metas = results_sacco_005.get("metadatas", [[]])[0]

print(f"Found {len(ids)} matching chunks.")
for doc_id, doc, meta in zip(ids, docs, metas):
    print(f"  - Document ID: {doc_id}")
    print(f"  - Metadata: {meta}")
    print(f"  - Chunk Content: {doc}")

# Verify that no other member's data leaked
leakage_found = any(meta.get("member_id") != "SACCO-005" for meta in metas)
if len(ids) > 0 and not leakage_found:
    print("\nSUCCESS: Only SACCO-005 data was returned. No leakage detected.")
else:
    print("\nFAILURE: Leakage detected or no data returned.")


# Case B: Querying specifically for Member SACCO-001 (to prove separation)
print("\n--- 2. Querying with RLS Filter for SACCO-001 ---")
results_sacco_001 = collection.query(
    query_texts=[query_text],
    n_results=2,
    where={"member_id": "SACCO-001"}
)

ids_001 = results_sacco_001.get("ids", [[]])[0]
docs_001 = results_sacco_001.get("documents", [[]])[0]
metas_001 = results_sacco_001.get("metadatas", [[]])[0]

print(f"Found {len(ids_001)} matching chunks.")
for doc_id, doc, meta in zip(ids_001, docs_001, metas_001):
    print(f"  - Document ID: {doc_id}")
    print(f"  - Metadata: {meta}")
    print(f"  - Chunk Content: {doc}")

leakage_found_001 = any(meta.get("member_id") != "SACCO-001" for meta in metas_001)
if len(ids_001) > 0 and not leakage_found_001:
    print("\nSUCCESS: Only SACCO-001 data was returned. No leakage detected.")
else:
    print("\nFAILURE: Leakage detected or no data returned.")

print("="*60 + "\n")
