from io import BytesIO

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

from .database import db, new_id


def save_image(image, session_id):
    try:
        with Image.open(BytesIO(image)) as picture:
            if picture.format != "JPEG" or picture.width * picture.height > 32_000_000:
                raise ValueError()
            picture.verify()
        with Image.open(BytesIO(image)) as picture:
            picture.load()
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        raise HTTPException(422, "Choose a valid JPEG photo")
    image_id = new_id()
    with db() as c:
        c.execute("INSERT INTO images VALUES(?,?,?)", (image_id, session_id, image))
    return image_id
