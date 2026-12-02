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

import requests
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
# Cap on a PDF fetched from a URL at accept time.
MAX_URL_PDF_BYTES = 100 * 1024 * 1024
# A browser-like User-Agent. Many publishers (PMC, Springer, etc.) 403 bare
# programmatic agents, so we present a common desktop browser string.
_BROWSER_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
# "%PDF-" — the required magic bytes at the start of every PDF file.
_PDF_MAGIC = b"%PDF-"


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


def _resolve_local_pdf_path(raw: Any) -> str:
    """Validate a local filesystem path to a PDF and return the absolute path.

    Accepts either a ``file://`` URL or a plain absolute path. Because
    Research Marker runs on the same machine as the agent, the agent can point
    us straight at a file the user already has (e.g. in ~/Downloads) with no
    bytes passing through the model. We validate the file exists, is a regular
    file, is not absurdly large, and actually begins with the PDF magic bytes.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise AgentEditError("Each paper needs a 'url', 'local_path', or file 'data'.")

    candidate = raw.strip()
    if candidate.lower().startswith("file://"):
        from urllib.parse import unquote, urlparse

        parsed = urlparse(candidate)
        # file:///abs/path -> parsed.path is the absolute path; unquote %20 etc.
        candidate = unquote(parsed.path)
        if not candidate:
            raise AgentEditError("Could not parse a file path from the file:// URL.")

    path = os.path.abspath(os.path.expanduser(candidate))

    if not os.path.isabs(path):
        raise AgentEditError("local_path must be an absolute path.")
    if not os.path.exists(path):
        raise AgentEditError(
            f"No file exists at that path: {path}. Check the location on this machine."
        )
    if not os.path.isfile(path):
        raise AgentEditError(f"The path is not a regular file: {path}.")

    try:
        size = os.path.getsize(path)
    except OSError as exc:
        raise AgentEditError(f"Could not read the file: {exc}") from exc
    if size <= 0:
        raise AgentEditError(f"The file is empty: {path}.")
    if size > MAX_URL_PDF_BYTES:
        raise AgentEditError(
            f"The file is larger than {MAX_URL_PDF_BYTES} bytes: {path}."
        )

    try:
        with open(path, "rb") as handle:
            head = handle.read(5)
    except OSError as exc:
        raise AgentEditError(f"Could not open the file: {exc}") from exc
    if not head.startswith(b"%PDF-"):
        raise AgentEditError(
            f"That file is not a PDF (missing %PDF- header): {path}."
        )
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
            raise AgentEditError(
                "Each paper must be an object with a 'url', 'local_path', or 'data'."
            )
        title = str(entry.get("title") or "").strip()[:255]
        folder_path = _normalize_folder_path(entry.get("folder_path"))
        has_url = bool(entry.get("url"))
        has_local = bool(entry.get("local_path"))
        has_data = bool(entry.get("data"))
        if sum([has_url, has_local, has_data]) > 1:
            raise AgentEditError(
                "Provide exactly one of 'url', 'local_path', or 'data' for a paper."
            )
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
        elif has_local:
            # The app runs on the same machine as the file: reference it by path
            # and copy it in at accept time. No bytes pass through the model.
            local_path = _resolve_local_pdf_path(entry.get("local_path"))
            if not title:
                title = (
                    os.path.basename(local_path).removesuffix(".pdf")[:255]
                    or "Imported paper"
                )
            staged.append(
                (
                    models.AgentEditItem.Kind.IMPORT_PDF,
                    {
                        "source": "local_path",
                        "local_path": local_path,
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
            raise AgentEditError(
                "Each paper needs a 'url', a 'local_path', or base64 file 'data'."
            )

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


def _download_pdf_to_document(url: str, title: str, folder):
    """Download a PDF from a URL and create a Document, validating it is a PDF.

    Hardened against the two failure modes agents hit in practice:

    * Publishers that 403 a bare programmatic User-Agent — we send a browser
      UA and an ``Accept: application/pdf`` header.
    * Endpoints that return an HTML error/interstitial page with a 200 and a
      ``.pdf`` URL — we check the leading ``%PDF-`` magic bytes and refuse to
      save anything that is not actually a PDF, raising a clear error instead
      of persisting an unopenable file.
    """
    from api.views import _next_document_sort_order

    safe_filename = get_valid_filename(f"{title}.pdf") or "paper.pdf"
    headers = {
        "User-Agent": _BROWSER_USER_AGENT,
        "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    temp_path = None
    try:
        try:
            response = requests.get(
                url,
                stream=True,
                timeout=(10, 120),
                headers=headers,
                allow_redirects=True,
            )
        except requests.RequestException as exc:
            raise AgentEditError(f"Could not download the PDF: {exc}") from exc

        with response:
            if response.status_code != 200:
                raise AgentEditError(
                    f"The URL returned HTTP {response.status_code}; it may require "
                    "sign-in or block automated downloads. Provide a direct PDF link "
                    "or upload the file."
                )

            content_type = (response.headers.get("content-type") or "").lower()
            content_length = response.headers.get("content-length")
            if content_length and int(content_length) > MAX_URL_PDF_BYTES:
                raise AgentEditError(
                    f"PDF is larger than {MAX_URL_PDF_BYTES} bytes."
                )

            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp_file:
                temp_path = temp_file.name
                bytes_written = 0
                first_chunk = True
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if not chunk:
                        continue
                    if first_chunk:
                        first_chunk = False
                        # Validate the real content, not the URL suffix or header.
                        if not chunk.lstrip()[:5].startswith(_PDF_MAGIC):
                            looks_html = (
                                "html" in content_type
                                or chunk.lstrip()[:15].lower().startswith(
                                    (b"<!doctype", b"<html")
                                )
                            )
                            hint = (
                                " The server returned a web page, not a PDF (the link "
                                "likely needs sign-in or is an article page, not the "
                                "raw PDF)."
                                if looks_html
                                else ""
                            )
                            raise AgentEditError(
                                "The downloaded file is not a valid PDF." + hint
                            )
                    bytes_written += len(chunk)
                    if bytes_written > MAX_URL_PDF_BYTES:
                        raise AgentEditError(
                            f"PDF exceeded {MAX_URL_PDF_BYTES} bytes."
                        )
                    temp_file.write(chunk)

            if not bytes_written:
                raise AgentEditError("The URL returned an empty response.")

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


def _save_local_pdf_to_document(temp_path: str, title: str, folder, *, consume: bool = True):
    """Create a Document from a PDF already on disk.

    Used for both inline uploads (``data`` -> a temp file we own) and
    ``local_path`` imports (a file the user owns). When ``consume`` is True the
    source file is removed afterwards (inline uploads); when False it is left
    in place (never delete the user's own file).
    """
    from api.views import _next_document_sort_order

    safe_filename = get_valid_filename(f"{title}.pdf") or "paper.pdf"
    try:
        if not os.path.isfile(temp_path):
            raise AgentEditError(
                "The PDF is no longer available at its path. Re-stage the paper."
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
        if consume and temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


def _apply_item(item: models.AgentEditItem, cache: dict[str, Any]) -> None:
    # Imported lazily to avoid a circular import at module load.
    from api.views import _apply_ocr_settings_to_document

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
            # Inline upload: we own the temp file, so consume it.
            document = _save_local_pdf_to_document(
                payload["temp_path"], title, folder, consume=True
            )
        elif source == "local_path":
            # The user's own file: re-validate (it may have moved since staging)
            # and copy it in without deleting the original.
            local_path = _resolve_local_pdf_path(payload["local_path"])
            document = _save_local_pdf_to_document(
                local_path, title, folder, consume=False
            )
        else:
            # Validated downloader: browser UA + %PDF magic-byte check, so bad
            # links fail loudly here instead of saving an unopenable file.
            document = _download_pdf_to_document(payload["url"], title, folder)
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
