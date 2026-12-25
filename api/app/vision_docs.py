"""Feature: Sarvam Vision document intake.

The existing upload path reads PDFs with pypdf, which returns nothing for a scan, a photo,
handwriting or most Indic-script documents. This path sends the file to Sarvam Vision
(`/doc-ai/v1/job/parse`), gets Markdown back with layout and tables intact, and indexes it
into the same `chunks` table the RAG already searches.

Fallback is explicit, never silent: the response says which engine produced the text and,
when Sarvam Vision failed, why.
"""
import io, json, logging, time, uuid

from . import config, rag, sarvam_ai, storage

log = logging.getLogger("vision_docs")

SCANNABLE = (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")


def meta_key(persona, filename: str) -> str:
    return f"personas/{persona.id}/documents/{filename}.insight.json"


def read_meta(persona, filename: str) -> dict:
    try:
        raw = storage.get(meta_key(persona, filename))
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}


def _pypdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    try:
        return "\n".join((page.extract_text() or "") for page in PdfReader(io.BytesIO(data)).pages)
    except Exception as e:
        log.warning("pypdf failed: %s", e)
        return ""


async def extract_text(data: bytes, filename: str, language: str = "", content_type: str = "") -> dict:
    """Return {text, engine, pages, error}. Sarvam Vision first, local extraction as the fallback."""
    lowered = filename.lower()
    if not lowered.endswith(SCANNABLE):
        raise ValueError("Send a PDF or an image (PNG, JPG, TIFF, WEBP).")
    vision_error = ""
    if sarvam_ai.available():
        try:
            parsed = await sarvam_ai.parse_document(data, filename, language=language, content_type=content_type)
            if parsed["markdown"].strip():
                return {"text": parsed["markdown"], "engine": "sarvam-vision", "pages": parsed.get("pages"),
                        "partial": parsed.get("status") == "partially_completed", "error": ""}
            vision_error = "Sarvam Vision returned no text"
        except Exception as e:
            vision_error = str(e)[:240]
            log.warning("Sarvam Vision parse failed: %s", e)
    elif not sarvam_ai.available():
        vision_error = "SARVAM_API_KEY is not configured"

    if lowered.endswith(".pdf"):
        text = _pypdf_text(data)
        if text.strip():
            return {"text": text, "engine": "pypdf", "pages": None, "error": vision_error}
        raise ValueError("No text found. This looks like a scan, and Sarvam Vision is unavailable: " + (vision_error or "unknown reason"))
    raise ValueError("Image documents need Sarvam Vision. " + (vision_error or ""))


async def ingest(s, persona, data: bytes, filename: str, content_type: str, language: str = "",
                 doc_content_type: str = "") -> dict:
    """Parse, chunk, embed and store one document for a persona."""
    started = time.perf_counter()
    result = await extract_text(data, filename, language=language, content_type=doc_content_type)
    text = result["text"]
    chunks = rag.chunk_text(text)
    if not chunks:
        raise ValueError("Nothing indexable came back from that document.")
    object_path = storage.put(f"personas/{persona.id}/documents/{uuid.uuid4().hex}-{filename}", data,
                              content_type or "application/octet-stream")
    meta = {"engine": result["engine"], "pages": result.get("pages"), "partial": bool(result.get("partial")),
            "vision_error": result.get("error", ""), "chars": len(text), "chunks": len(chunks),
            "needs_review": result["engine"] != "sarvam-vision" or bool(result.get("partial")),
            "language": language or "", "read_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        storage.put(meta_key(persona, filename), json.dumps(meta, ensure_ascii=False).encode(), "application/json")
    except Exception:
        log.exception("could not store document metadata for %s", filename)
    from .db import Chunk, DocumentAsset
    try:
        s.add(DocumentAsset(persona_id=persona.id, original_name=filename, object_path=object_path,
                            content_type=content_type or "application/octet-stream", size_bytes=len(data)))
        for chunk, vector in zip(chunks, rag.embed_many(chunks)):
            s.add(Chunk(persona_id=persona.id, source="doc:" + filename, text=chunk, embedding=json.dumps(vector)))
        s.commit()
    except Exception:
        s.rollback()
        try:
            storage.delete(object_path)
        except Exception:
            log.exception("could not remove document object after a database failure")
        raise
    # Anything not read by Sarvam Vision (or only partly read) is flagged for a human look
    # instead of being presented as if it were clean.
    needs_review = result["engine"] != "sarvam-vision" or bool(result.get("partial"))
    return {"name": filename, "chunks": len(chunks), "chars": len(text), "engine": result["engine"],
            "pages": result.get("pages"), "vision_error": result.get("error", ""),
            "needs_review": needs_review,
            "ms": round((time.perf_counter() - started) * 1000)}
