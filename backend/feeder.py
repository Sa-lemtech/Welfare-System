import os
import re
import sys
import PyPDF2
import pandas as pd
from vector_db import add_to_collection

def clean_text(text: str) -> str:
    """
    Cleans text by removing unnecessary whitespace and double spaces.
    """
    cleaned = re.sub(r'\s+', ' ', text)
    return cleaned.strip()

def process_pdf(file_path: str, filename: str):
    """
    Reads a PDF, extracts text page-by-page, cleans it, and adds to ChromaDB.
    """
    print(f"Processing PDF: {filename}...")
    try:
        with open(file_path, 'rb') as f:
            reader = PyPDF2.PdfReader(f)
            num_pages = len(reader.pages)
            print(f"Found {num_pages} pages in {filename}.")
            
            for page_idx, page in enumerate(reader.pages):
                page_num = page_idx + 1
                raw_text = page.extract_text()
                if not raw_text:
                    continue
                
                cleaned = clean_text(raw_text)
                if not cleaned:
                    continue
                
                # Generate unique ID
                doc_id = f"{filename}_page_{page_num}"
                print(f"Adding page {page_num}/{num_pages} (ID: {doc_id})...")
                add_to_collection(doc_id, cleaned)
                
    except Exception as e:
        print(f"Error processing PDF {filename}: {e}")

def process_csv(file_path: str, filename: str):
    """
    Reads a CSV row-by-row, turns each row into text, cleans it, and adds to ChromaDB.
    """
    print(f"Processing CSV: {filename}...")
    try:
        df = pd.read_csv(file_path)
        num_rows = len(df)
        print(f"Found {num_rows} rows in {filename}.")
        
        for idx, row in df.iterrows():
            row_num = idx + 1
            # Format row as column: value string representation
            row_items = [f"{col}: {val}" for col, val in row.items() if pd.notna(val)]
            row_text = ", ".join(row_items)
            
            cleaned = clean_text(row_text)
            if not cleaned:
                continue
            
            # Generate unique ID
            doc_id = f"{filename}_row_{row_num}"
            # Print progress every 10 rows or for first few
            if row_num <= 5 or row_num % 10 == 0:
                print(f"Adding row {row_num}/{num_rows} (ID: {doc_id})...")
            
            # Extract member_id if present in row
            metadata = {}
            if "member_id" in row and pd.notna(row["member_id"]):
                metadata["member_id"] = str(row["member_id"])
            
            add_to_collection(doc_id, cleaned, metadata=metadata)
            
    except Exception as e:
        print(f"Error processing CSV {filename}: {e}")

def feed_data(folder_path: str):
    """
    Scans the folder_path for PDF and CSV files and populates ChromaDB.
    """
    if not os.path.exists(folder_path):
        print(f"Folder '{folder_path}' does not exist. Creating it now...")
        os.makedirs(folder_path)
        print(f"Please place your CSV/PDF files in '{folder_path}' and run the script again.")
        return
        
    files = os.listdir(folder_path)
    supported_files = [f for f in files if f.lower().endswith(('.pdf', '.csv'))]
    
    if not supported_files:
        print(f"No PDF or CSV files found in '{folder_path}'.")
        return
        
    print(f"Found {len(supported_files)} supported files to process.\n")
    
    for filename in supported_files:
        file_path = os.path.join(folder_path, filename)
        if filename.lower().endswith('.pdf'):
            process_pdf(file_path, filename)
        elif filename.lower().endswith('.csv'):
            process_csv(file_path, filename)
        print("-" * 30)

if __name__ == "__main__":
    # Scan "./data_to_feed" directory relative to current directory
    target_folder = "./data_to_feed"
    print(f"Starting Kiki's Data Feeder...")
    print(f"Scanning directory: {os.path.abspath(target_folder)}\n")
    feed_data(target_folder)
    print("\nFeeder process finished.")
