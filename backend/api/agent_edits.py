"""Staging and application of agent-proposed library writes.

MCP agents never touch the real Folder/Document tables directly. Instead they
stage an :class:`AgentEditBatch` of proposed changes (create folders, import
PDFs by URL). The user then accepts or rejects the batch in the app:

* accept -> the batch is applied here (folders created, PDFs imported, OCR /
  context ingestion queued through the existing pipeline).
* reject -> the batch is marked rejected and never shown or applied again.

A single preference, ``user_preferences.ai.agent_writes.enabled``, gates all of
this. When it is off, staging is refused outright so an agent cannot even queue
changes.
"""

from __future__ import annotations

import base64
import binascii
import os
import tempfile
from typing import Any

from django.core.files import File
from django.db import transaction
from django.utils import timezone
from django.utils.text import get_valid_filename

from api import models
from api.errors import ResearchMarkerError
from api.user_preferences import deep_get, load_user_preferences

MAX_ITEMS_PER_BATCH = 200
# Allowed URL schemes for PDF import. http(s) only — no file:// / data: etc.
ALLOWED_PDF_SCHEMES = ("http://", "https://")
# Cap on an inlined (base64) PDF an agent may hand us directly.
MAX_INLINE_PDF_BYTES = 64 * 1024 * 1024


class AgentWritesDisabled(ResearchMarkerError):
    code = "agent_writes_disabled"
    http_status = 403


class AgentEditError(ResearchMarkerError):
    code = "agent_edit_invalid"
    http_status = 400


def agent_writes_enabled() -> bool:
    """Whether the user currently allows agents to stage library writes."""
    prefs = load_user_preferences()
    ai = deep_get(prefs, "ai", default={}) or {}
    agent_writes = ai.get("agent_writes") if isinstance(ai, dict) else None
    if not isinstance(agent_writes, dict):
        return False
    return bool(agent_writes.get("enabled", False))


def _require_writes_enabled() -> None:
    if not agent_writes_enabled():
        raise AgentWritesDisabled(
            "Agent write access is turned off in Research Marker. The user must "
            "enable it in Settings before you can create folders or add papers."
        )


def _normalize_folder_path(raw: Any) -> str:
    """Normalize a '/'-separated folder path.

    Returns "" for the root (Unassigned/top level). Rejects empty segments and
    overly long names. The returned value uses single forward slashes.
    """
    if raw in (None, ""):
        return ""
    if not isinstance(raw, str):
        raise AgentEditError("Folder path must be a string.")
    segments = [segment.strip() for segment in raw.replace("\\", "/").split("/")]
    segments = [segment for segment in segments if segment]
    for segment in segments:
        if len(segment) > 255:
            raise AgentEditError(f"Folder name too long: {segment[:40]}...")
    return "/".join(segments)


def _validate_pdf_url(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise AgentEditError("Each paper needs a 'url' or file 'data'.")
    url = raw.strip()
    if not url.lower().startswith(ALLOWED_PDF_SCHEMES):
        raise AgentEditError("PDF url must start with http:// or https://.")
    return url


def _store_inline_pdf(data: Any) -> str:
    """Decode a base64 PDF the agent handed us and save it to a temp file.

    Returns the temp file path. The bytes are written now (at staging time) so
    the agent process does not need to stay alive until the user reviews; the
    file is consumed and removed when the batch is applied.
    """
    if not isinstance(data, str) or not data.strip():
        raise AgentEditError("Inline PDF 'data' must be a base64 string.")
    payload = data.strip()
    # Tolerate a data: URL prefix, e.g. "data:application/pdf;base64,....".
    if payload.lower().startswith("data:"):
        _, _, payload = payload.partition(",")
    try:
        raw_bytes = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AgentEditError("Inline PDF 'data' is not valid base64.") from exc
    if not raw_bytes:
        raise AgentEditError("Inline PDF 'data' decoded to empty bytes.")
    if len(raw_bytes) > MAX_INLINE_PDF_BYTES:
        raise AgentEditError(
            f"Inline PDF exceeds {MAX_INLINE_PDF_BYTES} bytes. Use a URL instead."
        )
    if not raw_bytes[:5].startswith(b"%PDF-"):
        raise AgentEditError("Inline PDF 'data' does not look like a PDF file.")
    fd, path = tempfile.mkstemp(suffix=".pdf", prefix="agent_pdf_")
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw_bytes)
    return path


# ---------------------------------------------------------------------------
# Staging
# ---------------------------------------------------------------------------


def stage_batch(
    *,
    folders: list[dict[str, Any]] | None = None,
    papers: list[dict[str, Any]] | None = None,
    summary: str = "",
    source: str = "agent",
) -> models.AgentEditBatch:
    """Create a pending batch from proposed folders and papers.

    `folders`: list of {"path": "ML/Transformers"}.
    `papers`:  list of {"url", "title"?, "folder_path"?}.

    Nothing is applied here — the batch sits PENDING until the user reviews it.
    """
    _require_writes_enabled()

    folders = folders or []
    papers = papers or []
    if not folders and not papers:
        raise AgentEditError("Provide at least one folder to create or paper to add.")
    if len(folders) + len(papers) > MAX_ITEMS_PER_BATCH:
        raise AgentEditError(
            f"A batch may contain at most {MAX_ITEMS_PER_BATCH} items."
        )

    staged: list[tuple[str, dict[str, Any]]] = []

    for entry in folders:
        if isinstance(entry, str):
            entry = {"path": entry}
        if not isinstance(entry, dict):
            raise AgentEditError("Each folder must be a path string or object.")
        path = _normalize_folder_path(entry.get("path"))
        if not path:
            raise AgentEditError("A folder entry needs a non-empty 'path'.")
        staged.append((models.AgentEditItem.Kind.CREATE_FOLDER, {"path": path}))

    for entry in papers:
        if not isinstance(entry, dict):
            raise AgentEditError("Each paper must be an object with a 'url' or 'data'.")
        title = str(entry.get("title") or "").strip()[:255]
        folder_path = _normalize_folder_path(entry.get("folder_path"))
        has_url = bool(entry.get("url"))
        has_data = bool(entry.get("data"))
        if has_url and has_data:
            raise AgentEditError("Provide either 'url' or 'data' for a paper, not both.")
        if has_url:
            url = _validate_pdf_url(entry.get("url"))
            staged.append(
                (
                    models.AgentEditItem.Kind.IMPORT_PDF,
                    {
                        "source": "url",
                        "url": url,
                        "title": title,
                        "folder_path": folder_path,
                    },
                )
            )
        elif has_data:
            # Decode + persist the bytes now; store the temp path in the payload.
            temp_path = _store_inline_pdf(entry.get("data"))
            if not title:
                filename = str(entry.get("filename") or "").strip()
                title = (
                    filename.removesuffix(".pdf")[:255]
                    if filename
                    else "Imported paper"
                )
            staged.append(
                (
                    models.AgentEditItem.Kind.IMPORT_PDF,
                    {
                        "source": "file",
                        "temp_path": temp_path,
                        "title": title,
                        "folder_path": folder_path,
                    },
                )
            )
        else:
            raise AgentEditError("Each paper needs a 'url' or base64 file 'data'.")

    with transaction.atomic():
        batch = models.AgentEditBatch.objects.create(
            source=str(source or "agent")[:128],
            summary=str(summary or "")[:500],
            status=models.AgentEditBatch.Status.PENDING,
        )
        for index, (kind, payload) in enumerate(staged):
            models.AgentEditItem.objects.create(
                batch=batch,
                kind=kind,
                payload=payload,
                sort_order=index,
            )
    return batch


# ---------------------------------------------------------------------------
# Serialization (for the review UI)
# ---------------------------------------------------------------------------


def serialize_item(item: models.AgentEditItem) -> dict[str, Any]:
    payload = dict(item.payload or {})
    # Don't surface the on-disk temp path to the UI; show a clean indicator.
    if payload.pop("temp_path", None) is not None:
        payload["source"] = payload.get("source") or "file"
        payload["has_file"] = True
    return {
        "id": item.id,
        "kind": item.kind,
        "payload": payload,
        "status": item.status,
        "error": item.error,
        "created_folder_id": item.created_folder_id,
        "created_document_id": item.created_document_id,
    }


def serialize_batch(batch: models.AgentEditBatch) -> dict[str, Any]:
    items = list(batch.items.all())
    return {
        "id": str(batch.id),
        "source": batch.source,
        "status": batch.status,
        "summary": batch.summary,
        "error": batch.error,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
        "reviewed_at": batch.reviewed_at.isoformat() if batch.reviewed_at else None,
        "folder_count": sum(
            1 for item in items if item.kind == models.AgentEditItem.Kind.CREATE_FOLDER
        ),
        "paper_count": sum(
            1 for item in items if item.kind == models.AgentEditItem.Kind.IMPORT_PDF
        ),
        "items": [serialize_item(item) for item in items],
    }


def pending_batches() -> list[dict[str, Any]]:
    batches = models.AgentEditBatch.objects.filter(
        status=models.AgentEditBatch.Status.PENDING
    ).prefetch_related("items")
    return [serialize_batch(batch) for batch in batches]


# ---------------------------------------------------------------------------
# Applying / rejecting
# ---------------------------------------------------------------------------


def _resolve_or_create_folder(path: str, cache: dict[str, Any]):
    """Resolve a '/'-separated path to a Folder, creating segments as needed.

    Returns None for the root (empty path). `cache` memoizes resolved paths
    within a single apply() call.
    """
    # Imported lazily to avoid a circular import at module load.
    from api.views import _next_folder_sort_order

    if not path:
        return None
    if path in cache:
        return cache[path]

    parent = None
    accumulated = ""
    for segment in path.split("/"):
        accumulated = f"{accumulated}/{segment}" if accumulated else segment
        if accumulated in cache:
            parent = cache[accumulated]
            continue
        folder, _created = models.Folder.objects.get_or_create(
            parent=parent,
            name=segment,
            defaults={"sort_order": _next_folder_sort_order(parent.pk if parent else None)},
        )
        cache[accumulated] = folder
        parent = folder
    return parent


def _save_local_pdf_to_document(temp_path: str, title: str, folder):
    """Create a Document from a PDF already saved on disk (inline upload).

    Mirrors api.views._stream_pdf_to_document but for a local temp file. The
    temp file is removed afterwards.
    """
    from api.views import _next_document_sort_order

    safe_filename = get_valid_filename(f"{title}.pdf") or "paper.pdf"
    try:
        if not os.path.isfile(temp_path):
            raise AgentEditError(
                "The uploaded PDF is no longer available. Re-stage the paper."
            )
        folder_id = folder.pk if folder else None
        document = models.Document(
            title=title,
            folder=folder,
            sort_order=_next_document_sort_order(folder_id),
        )
        with open(temp_path, "rb") as handle:
            document.file.save(safe_filename, File(handle), save=True)
        return document
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


def _apply_item(item: models.AgentEditItem, cache: dict[str, Any]) -> None:
    # Imported lazily to avoid a circular import at module load.
    from api.views import _stream_pdf_to_document, _apply_ocr_settings_to_document

    payload = item.payload or {}
    if item.kind == models.AgentEditItem.Kind.CREATE_FOLDER:
        folder = _resolve_or_create_folder(payload.get("path", ""), cache)
        item.created_folder = folder
        item.status = models.AgentEditItem.Status.APPLIED
        item.save(update_fields=["created_folder", "status"])
        return

    if item.kind == models.AgentEditItem.Kind.IMPORT_PDF:
        folder = _resolve_or_create_folder(payload.get("folder_path", ""), cache)
        title = (payload.get("title") or "").strip() or "Imported paper"
        source = payload.get("source") or ("file" if payload.get("temp_path") else "url")
        if source == "file":
            document = _save_local_pdf_to_document(payload["temp_path"], title, folder)
        else:
            document = _stream_pdf_to_document(payload["url"], title, folder)
        # Default to skip OCR (searchable text pipeline still runs via context
        # ingestion); matches the lightweight import path used elsewhere.
        _apply_ocr_settings_to_document(document, skip_ocr=True, ocr_provider="paddleocr")
        item.created_document = document
        item.status = models.AgentEditItem.Status.APPLIED
        item.save(update_fields=["created_document", "status"])
        return

    raise AgentEditError(f"Unknown edit kind: {item.kind}")


def apply_batch(batch_id: str) -> dict[str, Any]:
    """Apply a pending batch. Raises AgentEditError if it is not pending."""
    try:
        batch = models.AgentEditBatch.objects.prefetch_related("items").get(pk=batch_id)
    except (models.AgentEditBatch.DoesNotExist, ValueError, TypeError):
        raise AgentEditError("That batch was not found.")

    if batch.status != models.AgentEditBatch.Status.PENDING:
        raise AgentEditError(f"Batch is already {batch.status}; it cannot be applied.")

    cache: dict[str, Any] = {}
    failures: list[str] = []

    # Apply folder creations first so papers can land in them.
    items = sorted(
        batch.items.all(),
        key=lambda item: (
            0 if item.kind == models.AgentEditItem.Kind.CREATE_FOLDER else 1,
            item.sort_order,
            item.id,
        ),
    )
    for item in items:
        try:
            _apply_item(item, cache)
        except Exception as exc:  # noqa: BLE001 - record per-item, keep going
            item.status = models.AgentEditItem.Status.FAILED
            item.error = str(exc)[:2000]
            item.save(update_fields=["status", "error"])
            failures.append(f"{item.kind}: {exc}")

    batch.reviewed_at = timezone.now()
    if failures:
        batch.status = models.AgentEditBatch.Status.FAILED
        batch.error = "\n".join(failures)[:4000]
    else:
        batch.status = models.AgentEditBatch.Status.ACCEPTED
        batch.error = ""
    batch.save(update_fields=["status", "error", "reviewed_at"])
    return serialize_batch(batch)


def reject_batch(batch_id: str) -> dict[str, Any]:
    """Mark a pending batch rejected. It is never applied or shown again."""
    try:
        batch = models.AgentEditBatch.objects.prefetch_related("items").get(pk=batch_id)
    except (models.AgentEditBatch.DoesNotExist, ValueError, TypeError):
        raise AgentEditError("That batch was not found.")

    if batch.status != models.AgentEditBatch.Status.PENDING:
        raise AgentEditError(f"Batch is already {batch.status}; it cannot be rejected.")

    # Clean up any inline PDF temp files staged for this batch; they are never used.
    for item in batch.items.all():
        payload = item.payload or {}
        temp_path = payload.get("temp_path")
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass

    batch.status = models.AgentEditBatch.Status.REJECTED
    batch.reviewed_at = timezone.now()
    batch.save(update_fields=["status", "reviewed_at"])
    return serialize_batch(batch)
