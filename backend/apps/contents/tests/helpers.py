import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image


def image_upload(fmt: str = "JPEG", *, size=(64, 48), exif: bool = False, name: str = "x") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    image = Image.new("RGB", size, "red")
    kwargs = {}
    if exif:
        data = Image.Exif()
        data[0x010F] = "SecretCamera"
        kwargs["exif"] = data
    image.save(buffer, format=fmt, **kwargs)
    return SimpleUploadedFile(f"{name}.{fmt.lower()}", buffer.getvalue(), content_type=f"image/{fmt.lower()}")
