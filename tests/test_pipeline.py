from datetime import datetime, timezone

import pytest
from conftest import FakeAnalyzer, FakeConnector

from photo_buck_babe.exceptions import GeminiError, GoogleDriveError, MetadataError
from photo_buck_babe.pipeline import AnalysisCache, run_pipeline, sample_evenly

BIRTH = datetime(2023, 1, 10, tzinfo=timezone.utc)


def run(tmp_path, connector, analyzer, **kw):
    args = dict(
        connector=connector,
        analyzer=analyzer,
        folder_id="pasta",
        baby_name="Ana",
        birth_date=BIRTH,
        output=tmp_path / "out" / "a.pdf",
        cache_dir=tmp_path / "cache",
        show_progress=False,
    )
    args.update(kw)
    return run_pipeline(**args)


def test_end_to_end_generates_valid_pdf(tmp_path, connector, analyzer):
    r = run(tmp_path, connector, analyzer, page_size="a4")
    assert r.output.read_bytes().startswith(b"%PDF")
    assert (r.listed, r.downloaded, r.analyzed) == (40, 40, 40)
    assert 0 < r.in_album <= 40 and r.skipped == []


def test_preview_processes_only_ten_photos(tmp_path, connector, analyzer):
    r = run(tmp_path, connector, analyzer, preview=True)
    assert r.listed == 40 and r.downloaded == 10 and analyzer.calls == 10


def test_sample_evenly_covers_whole_range():
    assert (
        sample_evenly(list(range(40)), 10)[0] == 0 and sample_evenly(list(range(40)), 10)[-1] == 39
    )
    assert sample_evenly([1, 2], 10) == [1, 2]


def test_second_run_uses_download_and_analysis_cache(tmp_path, connector, analyzer):
    run(tmp_path, connector, analyzer)
    d, a = connector.downloads, analyzer.calls
    run(tmp_path, connector, analyzer)
    assert (connector.downloads, analyzer.calls) == (d, a)  # nada refeito
    run(tmp_path, connector, analyzer, reanalyze=True)
    assert analyzer.calls == 2 * a and connector.downloads == d  # só a IA refeita


def test_failed_downloads_are_skipped(tmp_path, analyzer):
    r = run(tmp_path, FakeConnector(fail_download={"f001", "f002"}), analyzer)
    assert r.downloaded == 38 and len(r.skipped) == 2


def test_empty_folder(tmp_path, connector, analyzer):
    with pytest.raises(GoogleDriveError):
        run(tmp_path, connector, analyzer, folder_id="vazia")


def test_partial_ai_failure_uses_neutral_values(tmp_path, connector):
    an = FakeAnalyzer(fail_ids={"f003", "f004"})
    r = run(tmp_path, connector, an)
    assert r.analyzed == 38 and r.output.exists()


def test_total_ai_failure_aborts_before_rendering(tmp_path, connector):
    with pytest.raises(GeminiError):
        run(tmp_path, connector, FakeAnalyzer(fail_all=True))
    assert not (tmp_path / "out" / "a.pdf").exists()


def test_photos_without_any_date_abort(tmp_path, analyzer):
    c = FakeConnector(n=3)
    c.files = [type(f)(id=f.id, name="sem_data.jpg", mime_type=f.mime_type) for f in c.files]
    with pytest.raises(MetadataError):
        run(tmp_path, c, analyzer)


def test_analysis_cache_survives_corruption(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{quebrado")
    cache = AnalysisCache(p)
    assert cache.get("x") is None
    cache.put("x", {"quality": 7})
    assert AnalysisCache(p).get("x") == {"quality": 7}
    AnalysisCache(None).put("y", {})  # sem arquivo: não falha
