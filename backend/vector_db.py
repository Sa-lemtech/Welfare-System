import os
import chromadb

# Determine script directory and resolve project root path
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
storage_path = os.path.join(project_root, "kiki_db_storage")

# Initialize persistent ChromaDB client
print(f"Connecting to ChromaDB at: {storage_path}")
client = chromadb.PersistentClient(path=storage_path)

# Create or get collection
collection = client.get_or_create_collection(name="welfare_data")

def add_to_collection(doc_id: str, document_text: str, metadata: dict = None):
    """
    Adds a document chunk of financial records to the ChromaDB collection with optional metadata.
    """
    kwargs = {
        "ids": [doc_id],
        "documents": [document_text]
    }
    if metadata:
        kwargs["metadatas"] = [metadata]
    collection.add(**kwargs)

def query_collection(query_text: str, n_results: int = 3, metadata_filter: dict = None):
    """
    Performs a semantic search and returns the most relevant document chunks
    based on a user's question, with optional metadata filtering.
    """
    kwargs = {
        "query_texts": [query_text],
        "n_results": n_results
    }
    if metadata_filter:
        kwargs["where"] = metadata_filter
    results = collection.query(**kwargs)
    return results

if __name__ == "__main__":
    print("\n--- Running ChromaDB Connection and Verification ---")
    
    # Add dummy/test data to demonstrate function works
    test_id = "test_loan_policy_01"
    test_doc = "Welfare loan policy: Members are eligible for loans up to 3 times their accumulated savings."
    
    print(f"Adding test document: ID='{test_id}', Text='{test_doc}'")
    add_to_collection(test_id, test_doc)
    
    # Add another test document
    add_to_collection("test_savings_policy_02", "Monthly contributions must be submitted by the 5th day of every calendar month.")
    
    # Query test
    query = "How much can I borrow in a loan?"
    print(f"\nPerforming semantic search for: '{query}'")
    results = query_collection(query, n_results=1)
    
    print("\nRaw Results:")
    print(results)
    
    if results and "documents" in results and len(results["documents"][0]) > 0:
        print(f"\nMatching Document Found: '{results['documents'][0][0]}'")
        print("ChromaDB vector database check completed successfully!")
    else:
        print("\nNo matching documents found.")
