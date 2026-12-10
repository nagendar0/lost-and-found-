"""Unit tests for image validation, EXIF GPS stripping, and resizing."""

from io import BytesIO

import pytest
from fastapi import HTTPException
from PIL import Image

from app.infra.images import validate_and_sanitize_image


def _make_image_bytes(
    fmt: str = "PNG",
    size: tuple[int, int] = (1600, 1200),
    with_exif: bool = False,
) -> bytes:
    img = Image.new("RGB", size, color=(20, 120, 180))
    buf = BytesIO()
    if with_exif and fmt == "JPEG":
        exif = img.getexif()
        exif[0x010E] = "Sensitive GPS Note"
        img.save(buf, format="JPEG", exif=exif)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


def test_valid_image_is_resized_and_exif_stripped() -> None:
    raw = _make_image_bytes(fmt="JPEG", size=(2000, 1000), with_exif=True)
    cleaned = validate_and_sanitize_image(raw)

    with Image.open(BytesIO(cleaned)) as out:
        assert out.format == "JPEG"
        assert max(out.size) <= 1024
        assert len(out.getexif()) == 0


def test_oversized_image_rejected() -> None:
    raw = b"x" * (5 * 1024 * 1024 + 1)
    with pytest.raises(HTTPException) as exc:
        validate_and_sanitize_image(raw)
    assert exc.value.status_code == 413


def test_empty_and_corrupt_images_rejected() -> None:
    with pytest.raises(HTTPException) as empty_exc:
        validate_and_sanitize_image(b"")
    assert empty_exc.value.status_code == 400

    with pytest.raises(HTTPException) as bad_exc:
        validate_and_sanitize_image(b"not-an-image-at-all")
    assert bad_exc.value.status_code == 400


def test_unsupported_format_rejected() -> None:
    raw = _make_image_bytes(fmt="BMP", size=(100, 100))
    with pytest.raises(HTTPException) as exc:
        validate_and_sanitize_image(raw)
    assert exc.value.status_code == 400
