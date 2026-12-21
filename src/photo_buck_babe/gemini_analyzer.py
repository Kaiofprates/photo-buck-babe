"""Integração com a API do Gemini (Épico 4)."""

from __future__ import annotations

import io
import json
import logging
import random
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import Settings
from .exceptions import GeminiError
from .prompts import GROUPING_PROMPT, IMAGE_PROMPT, KNOWN_MILESTONES, SECTION_PROMPT

logger = logging.getLogger(__name__)

RETRYABLE_CODES = {429, 500, 502, 503, 504}
MAX_CAPTION_CHARS = 150
MAX_IMAGE_SIDE = 1024


def prepare_image(path: str | Path, max_side: int = MAX_IMAGE_SIDE) -> bytes:
    """Reduz e recodifica em JPEG sem EXIF (economiza tokens e não envia o GPS)."""
    try:
        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=85)
            return buf.getvalue()
    except (UnidentifiedImageError, OSError) as exc:
        raise GeminiError(f"Imagem ilegível: {path}: {exc}") from exc


def parse_json_response(text: str) -> dict[str, Any]:
    """Extrai um objeto JSON mesmo se vier em bloco ```json ou com texto ao redor."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise GeminiError("Resposta do Gemini sem JSON válido") from None
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise GeminiError("Resposta do Gemini sem JSON válido") from exc
    if not isinstance(data, dict):
        raise GeminiError("Resposta do Gemini não é um objeto JSON")
    return data


def truncate_caption(caption: str, limit: int = MAX_CAPTION_CHARS) -> str:
    caption = " ".join(str(caption).split())
    if len(caption) <= limit:
        return caption
    cut = caption[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:.- ")
    return cut + "…"


def normalize_analysis(raw: dict[str, Any]) -> dict[str, Any]:
    """Valida e normaliza a resposta da análise de imagem."""
    try:
        quality = int(round(float(raw.get("quality", 5))))
    except (TypeError, ValueError):
        quality = 5
    quality = max(1, min(10, quality))

    milestone = raw.get("milestone")
    if isinstance(milestone, str) and milestone.strip().lower() in KNOWN_MILESTONES:
        milestone = milestone.strip().lower()
    else:
        if milestone:
            logger.debug("Marco fora da lista ignorado: %r", milestone)
        milestone = None

    age = raw.get("estimated_age_months")
    age = age if isinstance(age, int) and not isinstance(age, bool) and 0 <= age <= 240 else None

    return {
        "description": str(raw.get("description") or "").strip(),
        "context": str(raw.get("context") or "").strip(),
        "caption": truncate_caption(raw.get("caption") or ""),
        "milestone": milestone,
        "quality": quality,
        "estimated_age_months": age,
    }


class GeminiAnalyzer:
    def __init__(
        self,
        client: Any,
        *,
        vision_model: str,
        text_model: str,
        requests_per_minute: int = 30,
        max_retries: int = 5,
        backoff_base: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._vision_model = vision_model
        self._text_model = text_model
        self._min_interval = 60.0 / max(1, requests_per_minute)
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._sleep = sleep
        self._clock = clock
        self._last_call: float | None = None

    @classmethod
    def from_settings(cls, settings: Settings) -> GeminiAnalyzer:
        client = genai.Client(api_key=settings.require_gemini_key())
        return cls(
            client,
            vision_model=settings.gemini_vision_model,
            text_model=settings.gemini_text_model,
            requests_per_minute=settings.gemini_requests_per_minute,
        )

    # ---- núcleo: rate limit + retry com backoff exponencial -------------
    def _throttle(self) -> None:
        if self._last_call is not None:
            wait = self._min_interval - (self._clock() - self._last_call)
            if wait > 0:
                self._sleep(wait)
        self._last_call = self._clock()

    def _generate(self, model: str, contents: list[Any], *, json_output: bool) -> str:
        config = types.GenerateContentConfig(
            response_mime_type="application/json" if json_output else "text/plain",
            temperature=0.7,
        )
        for attempt in range(self._max_retries + 1):
            self._throttle()
            try:
                response = self._client.models.generate_content(
                    model=model, contents=contents, config=config
                )
            except genai_errors.APIError as exc:
                code = getattr(exc, "code", None)
                if code not in RETRYABLE_CODES or attempt == self._max_retries:
                    raise GeminiError(f"Gemini retornou erro {code}: {exc}") from exc
                delay = self._backoff_base * (2**attempt) + random.uniform(0, 0.5)
                logger.warning("Gemini %s; nova tentativa %d em %.1fs", code, attempt + 2, delay)
                self._sleep(delay)
                continue
            except (OSError, TimeoutError) as exc:
                if attempt == self._max_retries:
                    raise GeminiError(f"Falha de rede com o Gemini: {exc}") from exc
                self._sleep(self._backoff_base * (2**attempt))
                continue
            text = getattr(response, "text", None)
            if not text:
                raise GeminiError("Gemini devolveu resposta vazia (possível bloqueio de segurança)")
            return text
        raise AssertionError("inalcançável")  # pragma: no cover

    # ---- API pública (SDD, seção 5) ------------------------------------
    def analyze_image(self, image_path: str | Path) -> dict[str, Any]:
        """Uma chamada por foto: descrição, contexto, legenda, marco, qualidade e idade aparente."""
        part = types.Part.from_bytes(data=prepare_image(image_path), mime_type="image/jpeg")
        text = self._generate(self._vision_model, [part, IMAGE_PROMPT], json_output=True)
        return normalize_analysis(parse_json_response(text))

    def generate_section_intro(
        self, period: str, highlights: list[str], baby_name: str = "o bebê"
    ) -> str:
        prompt = SECTION_PROMPT.format(
            age_period=period,
            baby_name=baby_name,
            highlights="; ".join(highlights) if highlights else "momentos do dia a dia",
        )
        return self._generate(self._text_model, [prompt], json_output=False).strip().strip('"')

    def group_by_theme(self, photos: list[dict[str, str]]) -> list[dict[str, Any]]:
        """photos: [{'id','date','description'}]. Devolve [{'title','image_ids'}] já validado."""
        if not photos:
            return []
        listing = "\n".join(
            f"- id={p['id']} | {p.get('date', '')} | {p.get('description', '')}" for p in photos
        )
        text = self._generate(
            self._text_model, [GROUPING_PROMPT.format(photos=listing)], json_output=True
        )
        data = parse_json_response(text)
        valid_ids = {p["id"] for p in photos}
        used: set[str] = set()
        groups: list[dict[str, Any]] = []
        for g in data.get("groups", []):
            if not isinstance(g, dict) or not g.get("title"):
                continue
            ids = []
            for i in g.get("image_ids", []):
                if i in valid_ids and i not in used:  # descarta ids inventados e repetidos
                    ids.append(i)
                    used.add(i)
            if ids:
                groups.append({"title": str(g["title"]).strip(), "image_ids": ids})
        return groups
