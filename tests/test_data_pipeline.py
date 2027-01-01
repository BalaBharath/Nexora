from datetime import date, timedelta

import pytest

from apps.api.app.services import data_pipeline


def test_split_date_range_is_inclusive_non_overlapping_and_bounded():
    chunks = data_pipeline.split_date_range(date(2024, 1, 1), date(2024, 2, 9), 31)
    assert chunks == [
        (date(2024, 1, 1), date(2024, 1, 31)),
        (date(2024, 2, 1), date(2024, 2, 9)),
    ]
    assert sum((right - left).days + 1 for left, right in chunks) == 40
    assert all((right - left).days < 31 for left, right in chunks)


def test_split_date_range_rejects_invalid_windows():
    with pytest.raises(ValueError, match="on or after"):
        data_pipeline.split_date_range(date(2024, 2, 1), date(2024, 1, 1))
    with pytest.raises(ValueError, match="max_days"):
        data_pipeline.split_date_range(date(2024, 1, 1), date(2024, 1, 2), 32)


def test_pit_chunks_respect_ten_thousand_bar_guard_for_every_timeframe():
    for timeframe, interval in data_pipeline.TIMEFRAME_MS.items():
        days = data_pipeline.pit_chunk_days(timeframe)
        assert days <= 31
        assert days * 86_400_000 // interval <= data_pipeline.MAX_PIT_BARS_PER_PAIR
        if days < 31:
            assert (days + 1) * 86_400_000 // interval > data_pipeline.MAX_PIT_BARS_PER_PAIR
    assert data_pipeline.pit_chunk_days("1m") == 6


def test_plan_covers_all_selected_pairs_and_timeframes_without_network(monkeypatch):
    monkeypatch.setattr(data_pipeline, "_storage_preflight", lambda *args: {
        "free_bytes": 10_000_000, "estimated_raw_plus_parquet_bytes": None,
        "estimate_complete_for_all_selected_pairs": False, "estimates_by_symbol": [],
    })
    plan = data_pipeline.build_data_pipeline_plan(
        symbols=["eurusd", "GBPUSD", "EURUSD"],
        start_date=date(2024, 1, 1), end_date=date(2024, 2, 9),
        timeframes=["1m", "30m", "1h"], include_pit=True,
    )
    assert plan["symbols"] == ["EURUSD", "GBPUSD"]
    assert plan["timeframes"] == ["1m", "30m", "1h"]
    assert plan["calendar_days"] == 40
    assert plan["maximum_s3_daily_objects_across_window_if_present"] == 80
    assert len(plan["acquisition_batches"]) == 2
    assert plan["network_requests_in_plan"] == 0
    assert plan["download_started"] is False
    assert any(item["timeframe"] == "1m" and item["calendar_days"] <= 6 for item in plan["pit_batches"])


def test_plan_rejects_non_forex_and_unknown_timeframes():
    with pytest.raises(ValueError, match="Unsupported Forex"):
        data_pipeline.build_data_pipeline_plan(
            symbols=["XAUUSD"], start_date=date(2024, 1, 1), end_date=date(2024, 1, 2)
        )
    with pytest.raises(ValueError, match="Unsupported timeframe"):
        data_pipeline.build_data_pipeline_plan(
            symbols=["EURUSD"], start_date=date(2024, 1, 1), end_date=date(2024, 1, 2),
            timeframes=["2m"],
        )


def test_download_requires_both_explicit_acknowledgements(monkeypatch):
    monkeypatch.setattr(data_pipeline, "_storage_preflight", lambda *args: {
        "free_bytes": 10_000_000, "estimated_raw_plus_parquet_bytes": 100,
        "estimate_complete_for_all_selected_pairs": True, "estimates_by_symbol": [],
    })
    with pytest.raises(ValueError, match="both Requester Pays and data-rights"):
        data_pipeline.run_data_pipeline(
            symbols=["EURUSD"], start_date=date(2024, 1, 1), end_date=date(2024, 1, 2),
            download_history=True,
        )


def test_download_requires_storage_ack_when_estimate_is_unknown(monkeypatch):
    monkeypatch.setattr(data_pipeline, "_storage_preflight", lambda *args: {
        "free_bytes": 10_000_000, "estimated_raw_plus_parquet_bytes": None,
        "estimate_complete_for_all_selected_pairs": False, "estimates_by_symbol": [],
    })
    with pytest.raises(ValueError, match="substantial disk space"):
        data_pipeline.run_data_pipeline(
            symbols=["EURUSD"], start_date=date(2024, 1, 1), end_date=date(2024, 1, 2),
            download_history=True, acknowledge_requester_pays=True, confirm_data_rights=True,
        )


def test_local_pipeline_builds_serially_and_persists_report(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(data_pipeline.config, "DATA_DIR", tmp_path / ".data")
    monkeypatch.setattr(data_pipeline, "_storage_preflight", lambda *args: {})
    monkeypatch.setattr(data_pipeline, "build_tick_bars_range", lambda symbol, start, end, frames, provider_id:
                        calls.append((symbol, start, end, tuple(frames))) or {
                            "built": len(frames), "skipped": 0, "missing_source_days": 0,
                            "failed": 0, "bars": 100, "ticks": 1000,
                        })
    report = data_pipeline.run_data_pipeline(
        symbols=["EURUSD", "GBPUSD"], start_date=date(2024, 1, 1),
        end_date=date(2024, 2, 9), timeframes=["5m", "30m"],
    )
    assert len(calls) == 4  # two pairs x two bounded date chunks
    assert report["status"] == "COMPLETED"
    assert report["download_requested"] is False
    assert report["download_results"] == []
    assert (tmp_path / ".data" / "pipeline_runs" / f"{report['run_id']}.json").is_file()


def test_download_and_pit_pipeline_uses_existing_services_and_chunks(monkeypatch, tmp_path):
    downloads, bars, pits, gates = [], [], [], []
    monkeypatch.setattr(data_pipeline.config, "DATA_DIR", tmp_path / ".data")
    monkeypatch.setattr(data_pipeline, "_storage_preflight", lambda *args: {
        "free_bytes": 10_000_000, "estimated_raw_plus_parquet_bytes": 100,
        "estimate_complete_for_all_selected_pairs": True, "estimates_by_symbol": [],
    })
    monkeypatch.setattr(data_pipeline, "assert_dukascopy_download_enabled", lambda: gates.append("checked"))
    monkeypatch.setattr(data_pipeline, "ingest_dukascopy_range", lambda symbol, start, end:
                        downloads.append((symbol, start, end)) or {"failed_days": 0, "completed_days": (end-start).days+1})
    monkeypatch.setattr(data_pipeline, "build_tick_bars_range", lambda symbol, start, end, frames, provider_id:
                        bars.append((symbol, start, end, tuple(frames))) or {"failed": 0, "built": len(frames)})
    monkeypatch.setattr(data_pipeline, "import_tick_archive_batch_to_pit", lambda **kwargs:
                        pits.append(kwargs) or {"results": [{"status": "COMPLETED"}], "rows_inserted": 1})

    report = data_pipeline.run_data_pipeline(
        symbols=["EURUSD"], start_date=date(2024, 1, 1), end_date=date(2024, 1, 3),
        timeframes=["1m", "30m"], download_history=True, prepare_pit=True,
        acknowledge_requester_pays=True, confirm_data_rights=True,
        acknowledge_storage_risk=True,
    )
    assert gates == ["checked"]
    assert len(downloads) == 1
    assert len(bars) == 1
    assert any(item["timeframe"] == "1m" for item in pits)
    assert any(item["timeframe"] == "30m" for item in pits)
    assert report["status"] == "COMPLETED"
    assert report["manifest_path"].endswith(f"{report['run_id']}.json")


def test_download_refuses_current_or_future_utc_day(monkeypatch):
    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).date()
    monkeypatch.setattr(data_pipeline, "_storage_preflight", lambda *args: {})
    with pytest.raises(ValueError, match="before the current UTC date"):
        data_pipeline.run_data_pipeline(
            symbols=["EURUSD"], start_date=today - timedelta(days=1), end_date=today,
            download_history=True, acknowledge_requester_pays=True,
            confirm_data_rights=True, acknowledge_storage_risk=True,
        )


def test_every_download_requires_storage_risk_ack_even_with_complete_sample(monkeypatch):
    monkeypatch.setattr(data_pipeline, "_storage_preflight", lambda *args: {
        "free_bytes": 10_000_000, "estimated_raw_plus_parquet_bytes": 100,
        "estimate_complete_for_all_selected_pairs": True, "estimates_by_symbol": [],
    })
    with pytest.raises(ValueError, match="substantial disk space"):
        data_pipeline.run_data_pipeline(
            symbols=["EURUSD"], start_date=date(2024, 1, 1), end_date=date(2024, 1, 2),
            download_history=True, acknowledge_requester_pays=True, confirm_data_rights=True,
        )


def test_download_blocks_when_sampled_archive_would_fill_disk(monkeypatch):
    monkeypatch.setattr(data_pipeline, "_storage_preflight", lambda *args: {
        "free_bytes": 10_000, "estimated_raw_plus_parquet_bytes": 9_500,
        "estimate_complete_for_all_selected_pairs": True, "estimates_by_symbol": [],
    })
    with pytest.raises(ValueError, match="95% of reported free disk space"):
        data_pipeline.run_data_pipeline(
            symbols=["EURUSD"], start_date=date(2024, 1, 1), end_date=date(2024, 1, 2),
            download_history=True, acknowledge_requester_pays=True,
            confirm_data_rights=True, acknowledge_storage_risk=True,
        )
