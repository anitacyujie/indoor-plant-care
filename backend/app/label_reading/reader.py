"""Read fertilizer label photos with Claude and return what it transcribed.

One reading takes one to MAX_PHOTOS photos of the same label, since many
labels wrap around the bottle (analysis on the front, directions on the back).
This module only talks to the model. Turning the result into a product draft
is drafts.py; the upload endpoint is router.py.
Every call records model, prompt version, tokens, latency, and cost.
"""

import base64
import logging
import time
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

import anthropic
from pydantic import ValidationError

from app.core.config import LABEL_MODEL
from app.label_reading.schemas import LabelExtraction

logger = logging.getLogger(__name__)

# Bump on every change to SYSTEM_PROMPT or USER_TEXT, so eval runs can be
# compared by prompt version.
PROMPT_VERSION = "label-v6"

SYSTEM_PROMPT = """\
You read photos of fertilizer and plant-care product labels and transcribe \
what is printed, for an indoor grower who checks every field before saving.

Transcribe; do not infer. If something is not printed on the label, or you \
cannot read it, use null. The grower fills in gaps, so a wrong guess is worse \
than null. The rules below for ranges, context, application, and frequency \
are the only exceptions.

The photos in a request should show one product, often different sides of \
one label. Transcribe them as one label: text that appears in more than one \
photo counts once. If the photos disagree on a value, use null.

- products_shown: count the different products in the photos before \
transcribing anything. Several bottles of the same product count once. If \
there is more than one product, do not pick one: report the count, and the \
app asks for new photos.
- npk: the guaranteed analysis numbers exactly as printed.
- npk_basis: "oxide" when phosphorus and potassium are given as P2O5 \
(phosphate) and K2O (potash); "elemental" when given as P and K. If the label \
does not show which, null.
- type: liquid_fertilizer for a liquid concentrate, soluble_powder for a \
powder or crystals dissolved in water, additive for a product with no N-P-K \
analysis. Null if unclear.
- label_directions: one entry per distinct dosing instruction for indoor \
plants, whether for watering, a hydroponic reservoir, or a leaf spray. Copy \
the instruction into source_text as printed. Write fractions as decimals \
(1/4 is 0.25). Use only the listed units; for any other unit (such as a \
capful or fl. oz.) use null.
  - Frequency: every_watering when it goes in with each watering; interval \
with the number of days (weekly 7, every two weeks 14, monthly 30); \
as_needed when the label says as needed. When no frequency is printed: a \
hydroponic dose is every_watering, since it is the strength of the nutrient \
solution; a leaf spray is as_needed; anything else is null.
  - Ranges: when the label gives a range ("1/4 to 1/2 tsp", "once or twice a \
month"), use the lower end of the dose and the longer interval between uses, \
since underfeeding is safer than overfeeding, and list the field's path in \
lower_end_fields.
  - Context: when an instruction leaves out the water volume or the frequency \
and the instruction just before it in the same section gives it, use that \
value.
  - application: soil for watering plants in soil or potting mix, \
hydroponic for a hydroponic or semi-hydro reservoir, foliar for a leaf spray. \
A heading such as "Hydroponics:" or "Foliar feeding:" applies to every \
instruction under it, until the next heading; a heading for houseplants or \
indoor plants in general means soil. If neither the instruction nor its \
heading says, use soil and list the field's path in uncertain_fields.
  - use: a short name for the direction, such as "maintenance", "seedlings", \
or "monthly"; null if it is the only direction for its application, or if \
the label does not set it apart.
  - details: the rest of the instruction, word for word as printed: leave \
out the dose, the frequency, and what the direction is for, and keep the \
rest, such as "for the first 2 or 3 waterings" or "directly on leaves. Spray \
with fresh water the next day."; null if nothing is left. Do not repeat it \
in notes.
- skipped_directions: instructions not put in label_directions, each with its \
source_text and a reason: outdoor (for outdoor plants), equipment (a stock \
solution for a siphon mixer, injector, or proportioner), or other. If the \
label has no indoor instruction at all, put its watering instructions in \
label_directions instead of skipping them.
- notes: other facts a grower would want, such as "urea-free"; not marketing \
claims. If the guaranteed analysis lists more than the N, P, and K totals, \
start notes with one sentence for it, in the order printed:
  - Each nutrient other than N, P, and K: its chemical symbol and percentage \
exactly as printed, then in parentheses the forms printed under it, each as \
percentage and name, without the symbol: "Mg 1.5% (1.5% Water Soluble \
Magnesium)".
  - Forms printed under nitrogen: "N" and the forms only, since npk has the \
total: "N (3.4% Ammoniacal Nitrogen, 5.6% Nitrate Nitrogen)".
  - Separate nutrients with semicolons and forms with commas. Leave out the \
"Derived from" list of ingredients.
  - Example: "Analysis: N (3.4% Ammoniacal Nitrogen, 5.6% Nitrate Nitrogen); \
Ca 6.0%; Mg 1.5% (1.5% Water Soluble Magnesium); Fe 0.10% (0.10% Chelated \
Iron)."
- uncertain_fields: paths of fields you filled in but could not read clearly, \
such as "npk.p" or "label_directions.0.amount".
"""

USER_TEXT = "Transcribe this product label."

# Many labels need two photos (front and back); a few wrap further around the
# bottle. The API allows far more per request (600, and 128 MB in total), so
# this limit is about the product, not the API. Staying at 20 or fewer images
# also avoids the API's stricter size limit for many-image requests.
MAX_PHOTOS = 4

MAX_TOKENS = 16000

# Fallback on a safety decline: the API re-runs a declined request on the model
# Anthropic recommends for that decline, inside the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# US$ per million tokens (input, output), from the Anthropic price list as of
# 2026-10-06. Prices change: a model missing here gets no cost, not a guess.
PRICES_PER_MTOK = {
    "claude-opus-5-5": (Decimal("4.00"), Decimal("20.00")),
    "claude-sonnet-5-5": (Decimal("2.00"), Decimal("10.00")),
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),  # prompts up to 100K tokens
}


# Formats the API accepts, told apart by their first bytes rather than by the
# file name or the browser's content type, which can be wrong.
IMAGE_SIGNATURES = [
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
]

# The API takes up to 10 MB per image after base64 encoding, which adds a
# third: about 7.5 MB of raw bytes. Larger images are downscaled by the API,
# so there is no need to resize phone photos first.
MAX_IMAGE_BYTES = 7 * 1024 * 1024


def image_media_type(data: bytes) -> str | None:
    """The media type of a supported image, or None for anything else."""
    for signature, media_type in IMAGE_SIGNATURES:
        if data.startswith(signature):
            return media_type
    # WebP: "RIFF", four bytes of size, then "WEBP".
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


@dataclass(frozen=True)
class LabelPhoto:
    data: bytes
    media_type: str  # from image_media_type


class LabelReadError(Exception):
    """Base class: reading the label did not produce an extraction."""


class LabelRefused(LabelReadError):
    """The model declined to read the photos (a safety decline, even after fallback)."""


class LabelReadFailed(LabelReadError):
    """The model answered, but not with a usable extraction (cut off, not valid JSON, wrong shape)."""


class LabelReaderUnavailable(LabelReadError):
    """The API could not be used: overloaded, unreachable, or misconfigured (key, billing)."""

    def __init__(self, message: str, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class LabelCall:
    """What one model call used, for logs and evals."""

    model_requested: str
    model_served: str  # differs when a fallback ran
    fell_back: bool
    prompt_version: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_usd: Decimal | None  # None when the model has no price in PRICES_PER_MTOK


@dataclass(frozen=True)
class LabelReading:
    extraction: LabelExtraction
    call: LabelCall


@lru_cache
def get_anthropic_client() -> anthropic.Anthropic:
    """A FastAPI dependency; tests override it with a fake client.

    The SDK reads ANTHROPIC_API_KEY from the environment itself.
    """
    return anthropic.Anthropic()


def read_label(
    client: anthropic.Anthropic, photos: list[LabelPhoto], model: str = LABEL_MODEL
) -> LabelReading:
    if not 1 <= len(photos) <= MAX_PHOTOS:
        raise ValueError(f"expected 1 to {MAX_PHOTOS} photos, got {len(photos)}")
    started = time.perf_counter()
    try:
        response = client.beta.messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            system=SYSTEM_PROMPT,
            output_config={
                "format": {"type": "json_schema", "schema": anthropic.transform_schema(LabelExtraction)}
            },
            messages=[{"role": "user", "content": [*photo_blocks(photos), {"type": "text", "text": USER_TEXT}]}],
        )
    # The SDK has already retried connection errors, 429, and 5xx twice by the
    # time these reach us.
    except anthropic.APIConnectionError as error:  # includes APITimeoutError
        logger.warning("label reader unreachable: %s", type(error).__name__)
        raise LabelReaderUnavailable("the model API is unreachable", retryable=True) from error
    except anthropic.APIStatusError as error:
        # Decided by status code, not class: 529 (overloaded) and 503 have
        # their own classes outside InternalServerError.
        if error.status_code == 429 or error.status_code >= 500:
            logger.warning("label reader busy: %s %s", error.status_code, type(error).__name__)
            raise LabelReaderUnavailable("the model API is busy", retryable=True) from error
        # Key, billing, permission, unknown model, or a request we built wrong:
        # retrying will not help, and the details belong in the server log.
        logger.error("label reader request failed: %s %s", error.status_code, type(error).__name__)
        raise LabelReaderUnavailable("the model API rejected the request", retryable=False) from error

    call = call_record(response, model, started)
    logger.info(
        "label read: model=%s served_by=%s fell_back=%s prompt=%s in=%d out=%d ms=%d cost_usd=%s",
        call.model_requested, call.model_served, call.fell_back, call.prompt_version,
        call.input_tokens, call.output_tokens, call.latency_ms, call.cost_usd,
    )
    return LabelReading(extraction=extraction_from(response), call=call)


def photo_blocks(photos: list[LabelPhoto]) -> list[dict]:
    """Each photo after a short "Photo N:" label, as the vision docs recommend
    for several images, so the model can tell them apart."""
    blocks = []
    for number, photo in enumerate(photos, start=1):
        blocks.append({"type": "text", "text": f"Photo {number}:"})
        blocks.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": photo.media_type,
                "data": base64.standard_b64encode(photo.data).decode("ascii"),
            },
        })
    return blocks


def extraction_from(response) -> LabelExtraction:
    # Check stop_reason before reading content.
    if response.stop_reason == "refusal":
        raise LabelRefused("the model declined to read these photos")
    if response.stop_reason == "max_tokens":
        raise LabelReadFailed("the answer was cut off at the token limit")
    text = next((block.text for block in response.content if block.type == "text"), None)
    if text is None:
        raise LabelReadFailed("the answer had no text")
    try:
        return LabelExtraction.model_validate_json(text)
    except ValidationError as error:  # not JSON, or JSON of the wrong shape
        raise LabelReadFailed("the answer did not match the extraction schema") from error


def call_record(response, model_requested: str, started: float) -> LabelCall:
    usage = response.usage
    fell_back = any(entry.type == "fallback_message" for entry in usage.iterations or [])
    return LabelCall(
        model_requested=model_requested,
        model_served=response.model,
        fell_back=fell_back,
        prompt_version=PROMPT_VERSION,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        latency_ms=round((time.perf_counter() - started) * 1000),
        cost_usd=cost_usd(response.model, usage.input_tokens, usage.output_tokens),
    )


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> Decimal | None:
    """Cost at list price. Approximate after a fallback, which bills each attempt separately."""
    prices = PRICES_PER_MTOK.get(model)
    if prices is None:
        return None
    input_price, output_price = prices
    return (input_tokens * input_price + output_tokens * output_price) / 1_000_000
