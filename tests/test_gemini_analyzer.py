import json
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors
from PIL import Image

from photo_buck_babe.exceptions import GeminiError
from photo_buck_babe.gemini_analyzer import (
    GeminiAnalyzer,
    normalize_analysis,
    parse_json_response,
    prepare_image,
    truncate_caption,
)


class FakeModels:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(text=item)


def analyzer(script, **kw):
    models = FakeModels(script)
    sleeps = []
    a = GeminiAnalyzer(
        SimpleNamespace(models=models),
        vision_model="v",
        text_model="t",
        sleep=sleeps.append,
        clock=lambda: 0.0,
        **kw,
    )
    return a, models, sleeps


def api_error(code):
    return genai_errors.APIError(code, {"error": {"message": "x", "status": "X"}})


@pytest.fixture
def photo(tmp_path):
    p = tmp_path / "f.jpg"
    Image.new("RGB", (3000, 2000), (1, 2, 3)).save(p)
    return p


GOOD = json.dumps(
    {
        "description": "Bebê rindo",
        "context": "sala",
        "caption": "Que sorriso!",
        "milestone": "Primeiro Sorriso",
        "quality": 9,
        "estimated_age_months": 3,
    }
)


def test_analyze_image_ok(photo):
    a, models, _ = analyzer([GOOD])
    r = a.analyze_image(photo)
    assert r["caption"] == "Que sorriso!" and r["milestone"] == "primeiro sorriso"
    assert r["quality"] == 9 and r["estimated_age_months"] == 3
    assert models.calls[0]["model"] == "v"


def test_retries_429_with_exponential_backoff(photo):
    # rpm alto: o intervalo do limitador (0,01s) fica fora da conta; sobra só o backoff.
    a, models, sleeps = analyzer([api_error(429), api_error(503), GOOD], requests_per_minute=6000)
    assert a.analyze_image(photo)["quality"] == 9
    assert len(models.calls) == 3
    backoffs = [s for s in sleeps if s > 1]
    assert 2 <= backoffs[0] < 3 and 4 <= backoffs[1] < 5  # 2s, 4s (+jitter)


def test_gives_up_after_max_retries(photo):
    a, models, _ = analyzer([api_error(429)] * 3, max_retries=2)
    with pytest.raises(GeminiError):
        a.analyze_image(photo)
    assert len(models.calls) == 3


def test_does_not_retry_client_errors(photo):
    a, models, _ = analyzer([api_error(400)])
    with pytest.raises(GeminiError):
        a.analyze_image(photo)
    assert len(models.calls) == 1


def test_empty_response_is_error(photo):
    a, _, _ = analyzer([""])
    with pytest.raises(GeminiError):
        a.analyze_image(photo)


def test_rate_limit_spaces_calls(photo):
    a, _, sleeps = analyzer([GOOD, GOOD], requests_per_minute=30)
    a.analyze_image(photo)
    a.analyze_image(photo)  # clock fixo em 0 => espera o intervalo inteiro (2s)
    assert sleeps == [2.0]


def test_prepare_image_downsizes_and_strips_exif(photo):
    data = prepare_image(photo)
    import io

    img = Image.open(io.BytesIO(data))
    assert max(img.size) <= 1024 and not img.getexif()


def test_prepare_image_bad_file(tmp_path):
    p = tmp_path / "x.jpg"
    p.write_bytes(b"nope")
    with pytest.raises(GeminiError):
        prepare_image(p)


@pytest.mark.parametrize(
    "text",
    [
        '```json\n{"a": 1}\n```',
        'Aqui está: {"a": 1} espero que goste',
        '{"a": 1}',
    ],
)
def test_parse_json_tolerant(text):
    assert parse_json_response(text) == {"a": 1}


@pytest.mark.parametrize("text", ["sem json", "[1,2]", "{quebrado"])
def test_parse_json_invalid(text):
    with pytest.raises(GeminiError):
        parse_json_response(text)


def test_normalize_clamps_and_validates():
    r = normalize_analysis(
        {"quality": 99, "milestone": "voou", "estimated_age_months": -4, "caption": "x" * 400}
    )
    assert r["quality"] == 10 and r["milestone"] is None and r["estimated_age_months"] is None
    assert len(r["caption"]) <= 150
    assert normalize_analysis({"quality": "abc"})["quality"] == 5
    assert normalize_analysis({"estimated_age_months": True})["estimated_age_months"] is None


def test_truncate_caption_on_word_boundary():
    out = truncate_caption("palavra " * 40)
    assert len(out) <= 150 and out.endswith("…") and "palavra…" in out


def test_section_intro_uses_text_model_and_strips_quotes():
    a, models, _ = analyzer(['"Que mês lindo!"'])
    assert a.generate_section_intro("1 Mês", ["primeiro sorriso"], "Ana") == "Que mês lindo!"
    call = models.calls[0]
    assert call["model"] == "t" and "Ana" in call["contents"][0] and "1 Mês" in call["contents"][0]


def test_group_by_theme_drops_invented_and_duplicate_ids():
    resp = json.dumps(
        {
            "groups": [
                {"title": "Parque", "image_ids": ["a", "b", "fantasma"]},
                {"title": "Banho", "image_ids": ["b", "c"]},  # b já usado
                {"title": "Vazio", "image_ids": ["zzz"]},
                {"image_ids": ["c"]},  # sem título
            ]
        }
    )
    a, _, _ = analyzer([resp])
    photos = [{"id": i, "date": "2023-01-01", "description": i} for i in "abc"]
    assert a.group_by_theme(photos) == [
        {"title": "Parque", "image_ids": ["a", "b"]},
        {"title": "Banho", "image_ids": ["c"]},
    ]
    assert a.group_by_theme([]) == []


def test_from_settings_requires_key(monkeypatch, tmp_path):
    from photo_buck_babe.config import load_settings
    from photo_buck_babe.exceptions import ConfigError

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ConfigError):
        GeminiAnalyzer.from_settings(load_settings(tmp_path / "x.env"))


def test_from_settings_builds_client(monkeypatch, tmp_path):
    from photo_buck_babe import gemini_analyzer as ga
    from photo_buck_babe.config import load_settings

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_VISION_MODEL", "modelo-x")
    made = {}
    monkeypatch.setattr(ga.genai, "Client", lambda api_key: made.setdefault("key", api_key))
    a = GeminiAnalyzer.from_settings(load_settings(tmp_path / "x.env"))
    assert made["key"] == "k" and a._vision_model == "modelo-x"


def test_network_error_is_retried(photo):
    a, models, _ = analyzer([TimeoutError("lento"), GOOD])
    assert a.analyze_image(photo)["quality"] == 9
    assert len(models.calls) == 2
