import io
import uuid
import base64
from pathlib import Path
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

# Optional HEIC/HEIF support (iOS photos)
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()  # allows Image.open() to read .heic/.heif
except Exception:
    # If pillow-heif isn't installed, we still work for JPEG/PNG/WebP;
    # HEIC will raise UnidentifiedImageError and we report a clear message.
    pass

SAFE_FORMAT = "JPEG"
QUALITY = 90

def _sanitize_pil_to_jpeg(pil_img: Image.Image) -> ContentFile:
    """
    Normalize orientation (EXIF), ensure 3-channel RGB, and re-encode to JPEG.
    """
    img = ImageOps.exif_transpose(pil_img)

    # Ensure 3-channel RGB (drop alpha/P/etc.)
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
    Convert an uploaded file (InMemoryUploadedFile/TemporaryUploadedFile)
    into a safe JPEG ContentFile. Raises ValueError with a readable message
    for unsupported/corrupt images.
    """
    try:
        raw = uploaded_file.read()
        uploaded_file.seek(0)
        pil = Image.open(io.BytesIO(raw))
        cf = _sanitize_pil_to_jpeg(pil)
    except UnidentifiedImageError:
        name = getattr(uploaded_file, "name", "image")
        raise ValueError(
            f"{name}: unsupported or corrupt image. "
            "If this is a HEIC photo, install HEIC support on the server."
        )
    except Exception as e:
        name = getattr(uploaded_file, "name", "image")
        raise ValueError(f"{name}: {e}")

    base = Path(getattr(uploaded_file, "name", f"car_image_{uuid.uuid4()}")).stem
    cf.name = f"{base}.jpg"
    return cf

def process_base64_to_contentfile(b64_value: str, base_name: str = "car_image") -> ContentFile:
    """
    Convert a data URL ('data:image/...;base64,....') into a safe JPEG ContentFile.
    Raises ValueError with a readable message if invalid or unsupported.
    """
    if ";base64," not in b64_value:
        raise ValueError("Invalid base64 payload")

    _, imgstr = b64_value.split(";base64,", 1)
    try:
        decoded = base64.b64decode(imgstr)
        pil = Image.open(io.BytesIO(decoded))
        cf = _sanitize_pil_to_jpeg(pil)
    except UnidentifiedImageError:
        raise ValueError("Base64 image: unsupported or corrupt image. "
                         "If this is a HEIC photo, install HEIC support on the server.")
    except Exception as e:
        raise ValueError(f"Base64 image: {e}")

    cf.name = f"{base_name}_{uuid.uuid4()}.jpg"
    return cf
