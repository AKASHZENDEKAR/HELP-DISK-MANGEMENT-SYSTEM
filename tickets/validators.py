"""
Strict file upload validation and safe filename utilities.

Prevents oversized files, dangerous executable extensions, disguised binary payloads,
and directory-traversal file names.
"""

import os
import uuid
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
TEXT_EXTENSIONS = {".txt", ".log", ".csv"}


def safe_attachment_upload_path(instance, filename: str) -> str:
    """Generate a non-guessable, non-executable upload path under ticket_attachments/."""
    _, ext = os.path.splitext(os.path.basename(filename or ""))
    clean_ext = ext.lower()
    if clean_ext not in settings.ALLOWED_ATTACHMENT_EXTENSIONS:
        clean_ext = ".bin"
    now = timezone.now()
    return f"ticket_attachments/{now:%Y/%m}/{uuid.uuid4().hex}{clean_ext}"


def validate_uploaded_file(uploaded_file) -> None:
    """
    Validate file size, extension allowlist, and magic-byte/content signature.

    Raises django.core.exceptions.ValidationError when validation fails.
    """
    if uploaded_file is None:
        return

    max_size = getattr(settings, "MAX_UPLOAD_SIZE_BYTES", 5 * 1024 * 1024)
    if uploaded_file.size > max_size:
        raise ValidationError(
            f"File size exceeds the maximum allowed limit of {max_size // (1024 * 1024)} MB."
        )

    if uploaded_file.size == 0:
        raise ValidationError("Empty files cannot be uploaded.")

    base_name = os.path.basename(uploaded_file.name or "")
    _, ext = os.path.splitext(base_name)
    ext = ext.lower()

    allowed_exts = getattr(
        settings,
        "ALLOWED_ATTACHMENT_EXTENSIONS",
        {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".txt", ".log", ".csv"},
    )
    if ext not in allowed_exts:
        raise ValidationError(
            f"Unsupported file type '{ext or 'unknown'}'. Allowed extensions: {', '.join(sorted(allowed_exts))}."
        )

    # Read a sample of content and verify magic headers before resetting file pointer
    try:
        current_pos = uploaded_file.tell()
    except Exception:
        current_pos = 0

    try:
        uploaded_file.seek(0)
        raw_bytes = uploaded_file.read()
    finally:
        uploaded_file.seek(current_pos)

    if ext == ".pdf":
        if not raw_bytes.lstrip().startswith(b"%PDF-"):
            raise ValidationError("The uploaded PDF file does not have a valid PDF signature.")
        return

    if ext in TEXT_EXTENSIONS:
        if b"\x00" in raw_bytes[:4096]:
            raise ValidationError("Binary content is not permitted inside text or log attachments.")
        try:
            raw_bytes[:8192].decode("utf-8")
        except UnicodeDecodeError:
            try:
                raw_bytes[:8192].decode("latin-1")
            except UnicodeDecodeError as exc:
                raise ValidationError("Text attachment could not be decoded as valid text.") from exc
        return

    if ext in IMAGE_EXTENSIONS:
        try:
            with Image.open(BytesIO(raw_bytes)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError, SyntaxError) as exc:
            raise ValidationError("Uploaded image file is corrupted or not a valid image.") from exc
