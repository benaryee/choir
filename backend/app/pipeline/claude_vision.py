"""One Claude call over score page images, shared by the OMR engines."""
from __future__ import annotations

import base64
import logging
from pathlib import Path

from ..config import Settings

logger = logging.getLogger(__name__)

_MAX_IMAGE_BYTES = 4_500_000  # the API rejects images over 5 MB
_DOWNSCALE_LONG_EDGE = 2400


def _image_block(path: Path) -> dict:
    data = path.read_bytes()
    media_type = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    if len(data) > _MAX_IMAGE_BYTES:
        # Noisy scans at 300 dpi can exceed the limit; a grayscale page at
        # ~200 dpi keeps sol-fa subscripts legible at a fraction of the size.
        import cv2

        gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        scale = _DOWNSCALE_LONG_EDGE / max(gray.shape)
        if scale < 1:
            gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        data = cv2.imencode(".png", gray)[1].tobytes()
        media_type = "image/png"
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": media_type,
            "data": base64.standard_b64encode(data).decode("ascii"),
        },
    }


def read_pages(
    image_paths: list[Path],
    prompt: str,
    settings: Settings,
    *,
    max_tokens: int,
    output_format: dict | None = None,
    effort: str = "high",
) -> str | None:
    """Send the pages and ``prompt`` to Claude and return its text reply.

    ``effort`` is how much work the model puts into the reply: less is faster
    and cheaper, and can be less careful.

    Returns ``None`` when Claude isn't configured or the call doesn't finish
    cleanly - the caller then continues down the OMR cascade.
    """
    if not settings.anthropic_api_key or not image_paths:
        return None
    try:
        import anthropic
    except ImportError:
        return None

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    content: list[dict] = [_image_block(p) for p in image_paths]
    content.append({"type": "text", "text": prompt})
    output_config: dict = {"effort": effort}
    if output_format is not None:
        output_config["format"] = output_format

    try:
        # Streaming: a full score can be a long response, which would risk an
        # HTTP timeout as a single blocking request.
        with client.beta.messages.stream(
            model=settings.anthropic_vision_model,
            max_tokens=max_tokens,
            thinking={"type": "adaptive"},
            output_config=output_config,
            # Re-run on Anthropic's recommended model if a safety classifier
            # declines the request, instead of failing the job.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
        ) as stream:
            message = stream.get_final_message()
    except anthropic.APIError as exc:
        logger.warning("Claude request failed: %s", exc)
        return None

    if message.stop_reason != "end_turn":
        logger.warning(
            "Claude stopped early (%s, request %s)",
            message.stop_reason, message._request_id,
        )
        return None

    return next((b.text for b in message.content if b.type == "text"), "")
