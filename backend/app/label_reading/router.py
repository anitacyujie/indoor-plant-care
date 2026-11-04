"""POST /products/draft: read label photos with Claude and return a draft.

The photos (form field "photos", one to MAX_PHOTOS) are sides of one label.
Nothing is saved: the user checks the draft, fixes what the problems list,
and saves it with POST /products. The photos are only held for the request.
"""

from dataclasses import asdict
from typing import Annotated

import anthropic
from fastapi import APIRouter, Depends, HTTPException, UploadFile, status

from app.label_reading.drafts import draft_from_extraction
from app.label_reading.reader import (
    MAX_IMAGE_BYTES,
    MAX_PHOTOS,
    LabelPhoto,
    LabelReaderUnavailable,
    LabelReadFailed,
    LabelRefused,
    get_anthropic_client,
    image_media_type,
    read_label,
)
from app.label_reading.schemas import LabelCallRead, LabelDraftResponse

router = APIRouter(prefix="/products", tags=["products"])

ClientDep = Annotated[anthropic.Anthropic, Depends(get_anthropic_client)]


@router.post("/draft")
def draft_from_photos(photos: list[UploadFile], client: ClientDep) -> LabelDraftResponse:
    if len(photos) > MAX_PHOTOS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Send at most {MAX_PHOTOS} photos of one label"
        )
    # Every photo is checked before calling the model, so a wrong file costs
    # nothing. Errors name the photo by its position, counting from 1.
    checked = [checked_photo(photo, number) for number, photo in enumerate(photos, start=1)]

    try:
        reading = read_label(client, checked)
    except LabelRefused as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The photos could not be read; try others") from error
    except LabelReadFailed as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The model did not return a usable reading") from error
    except LabelReaderUnavailable as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Label reading is unavailable; try again later") from error

    # Refused rather than drafted: a reading of two products may mix their
    # fields, and picking one of them would be a guess.
    shown = reading.extraction.products_shown
    if shown > 1:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "The photos show more than one product; photograph one product at a time",
        )
    if shown < 1:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "No product label was found in the photos")

    draft = draft_from_extraction(reading.extraction)
    return LabelDraftResponse(
        extraction=draft.extraction,
        product=draft.product,
        problems=draft.problems,
        call=LabelCallRead(**asdict(reading.call)),
    )


def checked_photo(photo: UploadFile, number: int) -> LabelPhoto:
    # Read one byte past the limit, so an oversized upload is caught without
    # reading all of it.
    data = photo.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"Photo {number} is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB",
        )
    media_type = image_media_type(data)
    if media_type is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"Photo {number} must be JPEG, PNG, GIF, or WebP"
        )
    return LabelPhoto(data, media_type)
