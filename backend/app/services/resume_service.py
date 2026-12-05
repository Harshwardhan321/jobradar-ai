import io

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_RESUME_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


class ResumeProcessingError(Exception):
    """Base error for resume validation and extraction failures."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def extract_pdf_text(file_bytes: bytes) -> str:
    """Validate PDF bytes in memory and extract text page by page."""
    if not file_bytes:
        raise ResumeProcessingError("Uploaded file is empty.", status_code=400)

    if len(file_bytes) > MAX_RESUME_SIZE_BYTES:
        raise ResumeProcessingError(
            "File exceeds the 5 MB maximum size limit.", status_code=413
        )

    if b"%PDF-" not in file_bytes[:1024]:
        raise ResumeProcessingError(
            "Invalid file content: only valid PDF files are accepted.", status_code=400
        )

    try:
        reader = PdfReader(io.BytesIO(file_bytes))
    except (PdfReadError, Exception) as exc:
        raise ResumeProcessingError(
            "Malformed or unreadable PDF file.", status_code=400
        ) from exc

    if len(reader.pages) == 0:
        raise ResumeProcessingError("PDF contains no pages.", status_code=422)

    pages_text: list[str] = []
    try:
        for page in reader.pages:
            text = (page.extract_text() or "").strip()
            if text:
                pages_text.append(text)
    except Exception as exc:
        raise ResumeProcessingError(
            "Failed to extract text from PDF.", status_code=400
        ) from exc

    extracted = "\n\n".join(pages_text).strip()
    if not extracted:
        raise ResumeProcessingError(
            "No extractable text found in PDF. Scanned or image-only PDFs are not supported yet (OCR is not enabled).",
            status_code=422,
        )

    return extracted


def build_resume_preview(text: str, max_chars: int = 250) -> str:
    """Return a concise single-line preview of extracted resume text."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= max_chars:
        return collapsed
    return f"{collapsed[:max_chars].rstrip()}..."
