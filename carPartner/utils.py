import io
import uuid
import base64
from pathlib import Path
from PIL import Image, ImageOps
from django.core.files.base import ContentFile

SAFE_FORMAT = "JPEG"
QUALITY = 90

def _sanitize_pil_to_jpeg(pil_img) -> ContentFile:
    """Normalize orientation, ensure RGB, re-encode to JPEG."""
    img = ImageOps.exif_transpose(pil_img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    elif img.mode == "L":
        img = img.convert("RGB")

    out = io.BytesIO()
    img.save(out, format=SAFE_FORMAT, quality=QUALITY, optimize=True)
    out.seek(0)
    return ContentFile(out.read())

def process_uploaded_file_to_contentfile(uploaded_file) -> ContentFile:
    """
    Takes an InMemoryUploadedFile/TemporaryUploadedFile, returns a safe JPEG ContentFile.
    Raises an Exception if the file is not a decodable image.
    """
    raw = uploaded_file.read()
    uploaded_file.seek(0)  # allow Django to read again if needed
    img = Image.open(io.BytesIO(raw))
    cf = _sanitize_pil_to_jpeg(img)
    base = Path(getattr(uploaded_file, "name", f"car_image_{uuid.uuid4()}")).stem
    cf.name = f"{base}.jpg"
    return cf

def process_base64_to_contentfile(b64_value: str, base_name: str = "car_image") -> ContentFile:
    """
    Accepts a 'data:image/...;base64,....' string, returns a safe JPEG ContentFile.
    Raises an Exception if the payload is invalid or not an image.
    """
    if ";base64," not in b64_value:
        raise ValueError("Invalid base64 payload")
    _, imgstr = b64_value.split(";base64,", 1)
    decoded = base64.b64decode(imgstr)

    img = Image.open(io.BytesIO(decoded))
    cf = _sanitize_pil_to_jpeg(img)
    cf.name = f"{base_name}_{uuid.uuid4()}.jpg"
    return cf
