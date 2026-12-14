import os
import shutil
from pathlib import Path
import fitz  # PyMuPDF
from docx import Document as DocxDocument
from pptx import Presentation

UPLOAD_DIR = Path("backend/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

def save_upload_file(file_upload, user_id: int, subject_id: int) -> str:
    """Saves uploaded file locally and returns path."""
    safe_filename = f"user_{user_id}_subj_{subject_id}_{file_upload.filename}"
    file_path = UPLOAD_DIR / safe_filename
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file_upload.file, buffer)
    return str(file_path)

def extract_text_per_page(file_path: str, doc_type: str) -> list[dict]:
    """
    Extracts text page-by-page from PDF, DOCX, or PPTX with safe error handling.
    Returns a list of dicts: [{'page': int, 'text': str, 'chapter': str}]
    """
    path = Path(file_path)
    ext = path.suffix.lower()
    pages_data = []

    try:
        if ext == ".pdf":
            doc = fitz.open(file_path)
            for page_num, page in enumerate(doc, start=1):
                text = page.get_text() or ""
                pages_data.append({
                    "page": page_num,
                    "text": text.strip() or "[Empty Page]",
                    "chapter": f"Page {page_num}"
                })
            doc.close()

        elif ext == ".docx":
            docx = DocxDocument(file_path)
            full_text = "\n".join([p.text for p in docx.paragraphs if p.text and p.text.strip()])
            if not full_text.strip():
                full_text = "[Empty Word Document]"
            
            chunk_size_words = 450
            words = full_text.split()
            for i in range(0, max(1, len(words)), chunk_size_words):
                chunk_words = words[i:i + chunk_size_words]
                page_num = (i // chunk_size_words) + 1
                pages_data.append({
                    "page": page_num,
                    "text": " ".join(chunk_words),
                    "chapter": f"Section {page_num}"
                })

        elif ext == ".pptx":
            prs = Presentation(file_path)
            for slide_num, slide in enumerate(prs.slides, start=1):
                slide_text = []
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        for paragraph in shape.text_frame.paragraphs:
                            if paragraph.text:
                                slide_text.append(paragraph.text)
                pages_data.append({
                    "page": slide_num,
                    "text": "\n".join(slide_text) or "[Empty Slide]",
                    "chapter": f"Slide {slide_num}"
                })
        else:
            raise ValueError(f"Unsupported file extension: {ext}")

    except Exception as e:
        # Fallback if parser fails so it doesn't crash silently
        pages_data = [{
            "page": 1,
            "chapter": "Overview",
            "text": f"Error parsing document content: {str(e)}"
        }]

    return pages_data

def chunk_text(pages_data: list[dict], target_chunk_size: int = 500, overlap: int = 150) -> list[dict]:
    """
    Splits page-wise text into manageable chunks preserving page and chapter metadata.
    """
    chunks = []
    for page_info in pages_data:
        page_num = page_info["page"]
        chapter = page_info["chapter"]
        text = page_info["text"]
        
        words = text.split()
        if not words:
            continue
            
        for i in range(0, len(words), target_chunk_size - overlap):
            chunk_words = words[i:i + target_chunk_size]
            chunk_text_str = " ".join(chunk_words)
            chunks.append({
                "page": page_num,
                "chapter": chapter,
                "text": chunk_text_str
            })
            if i + target_chunk_size >= len(words):
                break
    return chunks