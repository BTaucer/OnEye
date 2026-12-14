import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.core.exceptions import ApplicationError

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_SIDE = 2048
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def image_reencode_webp(*, upload) -> ContentFile:
    """Validate an uploaded image and re-encode it as WebP named `<uuid4>.webp`.

    Re-encoding drops EXIF and every other metadata block.
    """
    if upload.size > MAX_UPLOAD_BYTES:
        raise ApplicationError("Slika je prevelika (najviše 10 MB).")
    try:
        probe = Image.open(upload)
        probe.verify()
        upload.seek(0)
        image = Image.open(upload)
        if image.format not in ALLOWED_FORMATS:
            raise ApplicationError("Dopuštene su samo JPEG, PNG i WebP slike.")
        if image.width * image.height > MAX_PIXELS:
            raise ApplicationError("Slika ima previše piksela.")
        image = ImageOps.exif_transpose(image)
        image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as e:
        raise ApplicationError("Datoteka nije ispravna slika.") from e

    image.thumbnail((MAX_SIDE, MAX_SIDE))
    image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=85)  # layers: allow PIL encode to a buffer, not a model save; no exif= so metadata is dropped
    return ContentFile(buffer.getvalue(), name=f"{uuid.uuid4()}.webp")
