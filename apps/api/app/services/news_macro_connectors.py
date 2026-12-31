from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from uuid import uuid4

import httpx

from ..core.database import db_session
from ..core.config import DATA_DIR
from .point_in_time import _dt, record_fact
from .news_macro_intelligence import analyze_market_relevance
from .event_store import utc_now

GDELT_DOC_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
FRED_OBSERVATIONS_URL = "https://api.stlouisfed.org/fred/series/observations"
FRED_SERIES_URL = "https://api.stlouisfed.org/fred/series"
MAX_CALENDAR_CSV_BYTES = 5 * 1024 * 1024
MAX_CALENDAR_ROWS = 5000
GDELT_GKG_BASE_URL = "https://data.gdeltproject.org/gkg"
GDELT_GKG_MAX_DAYS = 7
GDELT_GKG_MAX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024
GDELT_GKG_MAX_ROWS_PER_DAY = 250_000
GDELT_GKG_MAX_FACTS_PER_DAY = 1_000
FRED_SERIES_REGISTRY = {
    "CPIAUCSL": "US CPI, all urban consumers",
    "CPILFESL": "US core CPI, less food and energy",
    "PCEPI": "US PCE price index",
    "UNRATE": "US unemployment rate",
    "PAYEMS": "US total nonfarm payrolls",
    "FEDFUNDS": "US federal funds effective rate",
    "GDPC1": "US real gross domestic product",
}


class ProviderError(RuntimeError):
    pass


def _parse_iso(value: str, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO-8601 date/time") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _gdelt_stamp(value: str) -> str:
    parsed = datetime.strptime(value, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    return parsed.isoformat()


def _conservative_vintage_timestamp(value: str) -> str:
    """FRED/ALFRED vintage dates are date precision; expose only at UTC day end."""
    parsed = date.fromisoformat(value)
    return datetime.combine(parsed, time(23, 59, 59), tzinfo=timezone.utc).isoformat()


def _record_provider_fact(*, fact_key: str, fact_type: str, scope: str | None,
                          event_time: str, source_available_at: str | None,
                          published_at: str | None = None, public_available_at: str | None = None,
                          source_id: str, source_name: str, source_revision: str | None,
                          payload: dict[str, Any]) -> dict[str, Any]:
    """Idempotently append a new provider revision without overwriting old facts."""
    with db_session() as conn:
        existing = conn.execute(
            "SELECT revision,source_revision,payload_json FROM pit_facts WHERE fact_key=? ORDER BY revision DESC",
            (fact_key,),
        ).fetchall()
    payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    for row in existing:
        if row["source_revision"] == source_revision and row["payload_json"] == payload_json:
            return {"inserted": False, "deduplicated": True, "fact_id": None}
    next_revision = max((int(row["revision"]) for row in existing), default=0) + 1
    return record_fact(
        fact_key=fact_key, fact_type=fact_type, scope=scope, event_time=event_time,
        published_at=published_at, public_available_at=public_available_at, source_available_at=source_available_at,
        source_id=source_id, source_name=source_name, source_revision=source_revision,
        revision=next_revision, payload=payload,
    )


def _store_sync_run(provider_id: str, dataset_type: str, status: str, request: dict[str, Any],
                    seen: int, inserted: int, duplicates: int, error: str | None = None) -> str:
    sync_id = str(uuid4())
    now = utc_now()
    safe_request = {k: v for k, v in request.items() if k.lower() not in {"api_key", "token", "secret", "password"}}
    with db_session() as conn:
        conn.execute("""INSERT INTO intelligence_sync_runs
        (sync_id,provider_id,dataset_type,started_at,finished_at,status,request_json,
         records_seen,facts_inserted,duplicates_ignored,error)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (
            sync_id, provider_id, dataset_type, now, now, status,
            json.dumps(safe_request, sort_keys=True), seen, inserted, duplicates, (error or "")[:1000],
        ))
    return sync_id


def provider_status() -> dict[str, Any]:
    return {
        "gdelt": {"configured": True, "authentication": "not_required", "coverage": "DOC API recent search; approximately three months"},
        "gdelt_gkg": {"configured": True, "authentication": "not_required", "coverage": "Historical daily GKG 2.1 archives; explicit bounded CLI import only"},
        "fred_alfred": {"configured": bool(os.getenv("NEXORA_FRED_API_KEY", "").strip()),
                        "authentication": "NEXORA_FRED_API_KEY environment variable",
                        "coverage": "US macro series and dated vintage revisions"},
        "ecb_and_other_official_sources": {"configured": False,
                        "authentication": "provider-specific",
                        "coverage": "Use timestamped economic-release CSV import in this build; no release-time inference"},
    }


def _currency_scope_from_fred(series_id: str, title: str) -> str:
    sid = series_id.upper()
    text = title.lower()
    if sid.startswith(("DEX", "EXUSEU", "EXJPUS")):
        return "USD"
    return "USD"


def sync_fred_series(series_id: str, observation_start: str, observation_end: str) -> dict[str, Any]:
    api_key = os.getenv("NEXORA_FRED_API_KEY", "").strip()
    if not api_key:
        raise ProviderError("FRED API key is not configured. Add NEXORA_FRED_API_KEY to your local .env file and restart Nexora.")
    series_id = series_id.upper().strip()
    if series_id not in FRED_SERIES_REGISTRY:
        raise ValueError(f"This build supports the verified starter FRED series only: {', '.join(FRED_SERIES_REGISTRY)}. Use timestamped calendar CSV for other currencies/series.")
    start = date.fromisoformat(observation_start)
    end = date.fromisoformat(observation_end)
    if start > end or end > datetime.now(timezone.utc).date():
        raise ValueError("Choose a valid observation window ending no later than today")
    if (end - start).days > 365 * 40:
        raise ValueError("A single FRED import is limited to 40 years; use a narrower period")

    try:
        with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=True) as client:
            meta_response = client.get(FRED_SERIES_URL, params={
                "series_id": series_id, "api_key": api_key, "file_type": "json",
            })
            meta_response.raise_for_status()
            metadata = meta_response.json().get("seriess", [])
            if not metadata:
                raise ProviderError(f"FRED did not return metadata for series {series_id}")
            series = metadata[0]
            obs_response = client.get(FRED_OBSERVATIONS_URL, params={
                "series_id": series_id, "api_key": api_key, "file_type": "json",
                "observation_start": observation_start, "observation_end": observation_end,
                "realtime_start": "1776-07-04", "realtime_end": "9999-12-31",
                "output_type": 3, "sort_order": "asc", "limit": 10000, "offset": 0,
            })
            obs_response.raise_for_status()
            body = obs_response.json()
    except httpx.HTTPError as exc:
        raise ProviderError(f"FRED request failed ({type(exc).__name__}). Check connectivity and retry.") from exc
    except (ValueError, KeyError) as exc:
        raise ProviderError("FRED returned an unexpected response format") from exc

    observations = body.get("observations", [])
    if int(body.get("count", len(observations))) > 10000:
        raise ValueError("FRED returned more than 10,000 vintage rows. Narrow the observation date range.")
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in observations:
        value = str(item.get("value", "."))
        if value in {".", "", "None"}:
            continue
        vintage = item.get("realtime_start")
        obs_date = item.get("date")
        if not vintage or not obs_date:
            continue
        try:
            float(value)
            date.fromisoformat(vintage)
            date.fromisoformat(obs_date)
        except ValueError:
            continue
        grouped.setdefault(obs_date, []).append(item)

    scope = _currency_scope_from_fred(series_id, series.get("title", ""))
    inserted = duplicates = seen = 0
    for obs_date, versions in sorted(grouped.items()):
        unique_vintages: dict[str, dict[str, Any]] = {}
        for item in versions:
            unique_vintages[str(item["realtime_start"])] = item
        for vintage, item in sorted(unique_vintages.items()):
            seen += 1
            payload = {
                "provider": "FRED/ALFRED", "series_id": series_id,
                "series_title": series.get("title", series_id),
                "observation_date": obs_date, "value": float(item["value"]),
                "units": series.get("units"), "frequency": series.get("frequency"),
                "seasonal_adjustment": series.get("seasonal_adjustment"),
                "observation_kind": "ACTUAL_OR_REVISED_VALUE",
                "vintage_date": vintage,
                "availability_precision": "DATE_ONLY_CONSERVATIVE_UTC_DAY_END",
                "market_intelligence": analyze_market_relevance(series.get("title", series_id), scope=scope),
            }
            result = _record_provider_fact(
                fact_key=f"FRED:{series_id}:{obs_date}", fact_type="MACRO", scope=scope,
                event_time=f"{obs_date}T00:00:00+00:00",
                source_available_at=_conservative_vintage_timestamp(vintage),
                source_id=series_id, source_name="fred_alfred", source_revision=vintage,
                payload=payload,
            )
            inserted += int(result.get("inserted", False))
            duplicates += int(result.get("deduplicated", False))

    request = {"series_id": series_id, "observation_start": observation_start,
               "observation_end": observation_end, "output_type": 3}
    sync_id = _store_sync_run("fred_alfred", "MACRO", "COMPLETED", request, seen, inserted, duplicates)
    return {"sync_id": sync_id, "provider": "fred_alfred", "series_id": series_id,
            "series_title": series.get("title", series_id), "vintage_rows_seen": seen,
            "facts_inserted": inserted, "duplicates_ignored": duplicates,
            "availability_policy": "SOURCE_TIMESTAMP_RECONSTRUCTION",
            "availability_note": "ALFRED vintage dates are date precision; Nexora conservatively exposes each vintage only at 23:59:59 UTC on that date. This is not an intraday release timestamp."}


def sync_gdelt_news(query: str, start_at: str | None = None, end_at: str | None = None,
                    max_records: int = 100) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    end = _parse_iso(end_at, "end_at") if end_at else now
    start = _parse_iso(start_at, "start_at") if start_at else end - timedelta(days=89)
    if start >= end:
        raise ValueError("start_at must be earlier than end_at")
    if end > now + timedelta(minutes=1):
        raise ValueError("GDELT search end_at cannot be in the future")
    if start < now - timedelta(days=90):
        raise ValueError("GDELT DOC search is limited to approximately the most recent three months. Use GDELT GKG bulk archives or a timestamped CSV for older history.")
    if not 1 <= int(max_records) <= 250:
        raise ValueError("max_records must be between 1 and 250")
    params = {
        "query": query, "mode": "ArtList", "format": "json", "sort": "DateDesc",
        "MAXRECORDS": int(max_records), "STARTDATETIME": start.strftime("%Y%m%d%H%M%S"),
        "ENDDATETIME": end.strftime("%Y%m%d%H%M%S"),
    }
    try:
        response = httpx.get(GDELT_DOC_URL, params=params, timeout=httpx.Timeout(35.0, connect=10.0))
        response.raise_for_status()
        body = response.json()
    except httpx.HTTPError as exc:
        raise ProviderError(f"GDELT request failed ({type(exc).__name__}). Check connectivity and retry.") from exc
    except ValueError as exc:
        raise ProviderError("GDELT returned an unexpected response format") from exc
    articles = body.get("articles") or []
    inserted = duplicates = 0
    for article in articles:
        url = str(article.get("url") or "").strip()
        title = str(article.get("title") or "").strip()
        seen = str(article.get("seendate") or "").strip()
        if not url or not title or not seen:
            continue
        try:
            seen_at = _gdelt_stamp(seen)
        except ValueError:
            continue
        relevance = analyze_market_relevance(title, scope=None)
        currencies = relevance["currencies"]
        payload = {
            "provider": "GDELT DOC 2.0", "headline": title, "url": url,
            "domain": article.get("domain"), "language": article.get("language"),
            "source_country": article.get("sourcecountry"),
            "gdelt_first_seen_at": seen_at,
            "event_time_semantics": "GDELT_FIRST_SEEN_NOT_UNDERLYING_EVENT_TIME",
            "published_at_semantics": "NOT_PROVIDED_BY_THIS_ARTICLE_LIST_RESPONSE",
            "market_intelligence": relevance,
        }
        result = _record_provider_fact(
            fact_key="GDELT:" + hashlib.sha256(url.encode("utf-8")).hexdigest(),
            fact_type="NEWS", scope=",".join(currencies) if currencies else None,
            event_time=seen_at, source_available_at=seen_at,
            source_id=(article.get("domain") or "gdelt_doc")[:100], source_name="gdelt_doc",
            source_revision=seen, payload=payload,
        )
        inserted += int(result.get("inserted", False))
        duplicates += int(result.get("deduplicated", False))
    request = {"query": query, "start_at": start.isoformat(), "end_at": end.isoformat(), "max_records": max_records}
    sync_id = _store_sync_run("gdelt_doc", "NEWS", "COMPLETED", request, len(articles), inserted, duplicates)
    return {"sync_id": sync_id, "provider": "gdelt_doc", "articles_seen": len(articles),
            "facts_inserted": inserted, "duplicates_ignored": duplicates,
            "availability_policy": "SOURCE_TIMESTAMP_RECONSTRUCTION",
            "availability_note": "GDELT seendate is the time GDELT first saw the article, not the publisher's verified publication time. Public-information replay is intentionally unavailable for these rows."}



GKG_V21_FIELD_COUNT = 27


def _gkg_timestamp(value: str, *, field: str) -> str | None:
    raw = (value or "").strip()
    if not raw or raw == "0":
        return None
    formats = ("%Y%m%d%H%M%S", "%Y%m%d")
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def _parse_gkg_v21_row(fields: list[str]) -> dict[str, Any] | None:
    """Extract a compact Forex-relevant article record from one GKG 2.1 TSV row.

    The daily files are headerless and tab-delimited. Column order follows the
    published GKG 2.1 codebook; malformed/unknown records are skipped, not guessed.
    """
    if len(fields) != GKG_V21_FIELD_COUNT:
        return None
    record_id = fields[0].strip()
    if not re.match(r"^\d{14}-(?:T)?\d+$", record_id):
        return None
    batch_stamp = record_id.split("-", 1)[0]
    source_available_at = _gkg_timestamp(batch_stamp, field="GKGRECORDID")
    if not source_available_at:
        return None
    # The daily GKG 2.1 wire order is stable: record id, publication timestamp,
    # collection id, source name, document id, then the analytical fields.
    if fields[2].strip() != "1":  # WEB collection only; do not pretend citations/videos are URLs.
        return None
    url = fields[4].strip()
    if not url.startswith(("http://", "https://")):
        return None
    source_common_name = fields[3].strip()[:200]
    themes = [x.strip() for x in fields[7].split(";") if x.strip()][:40]
    locations = [x.split("#", 2)[1].strip() for x in fields[9].split(";") if len(x.split("#")) > 1][:25]
    persons = [x.strip() for x in fields[11].split(";") if x.strip()][:25]
    organizations = [x.strip() for x in fields[13].split(";") if x.strip()][:25]
    all_names = [x.split(",", 1)[0].strip() for x in fields[23].split(";") if x.strip()][:30]
    tone_raw = fields[15].split(",") if fields[15].strip() else []
    tone = None
    if tone_raw:
        try:
            tone = float(tone_raw[0])
        except ValueError:
            tone = None
    publication_at = _gkg_timestamp(fields[1], field="V2.1DATE")
    analysis_text = " ".join([source_common_name, " ".join(themes), " ".join(locations),
                               " ".join(persons), " ".join(organizations), " ".join(all_names)])
    relevance = analyze_market_relevance(analysis_text)
    currencies = relevance.get("currencies", [])
    if not currencies:
        return None
    headline_parts = organizations[:2] + themes[:2]
    headline = "GDELT indexed article"
    if headline_parts:
        headline += " — " + "; ".join(headline_parts)
    return {
        "record_id": record_id,
        "url": url[:2000],
        "source_common_name": source_common_name,
        "published_at": publication_at,
        "public_available_at": publication_at,
        "event_time": publication_at or source_available_at,
        "gkg_batch_at": source_available_at,
        "scope": ",".join(currencies),
        "headline": headline[:500],
        "themes": themes,
        "locations": locations,
        "persons": persons,
        "organizations": organizations,
        "all_names": all_names,
        "tone": tone,
        "market_intelligence": relevance,
    }


def _download_gkg_archive(client: httpx.Client, day: date, archive_dir: Path, max_compressed_bytes: int) -> tuple[Path | None, str | None, str | None]:
    """Stream one bounded daily ZIP into .data and return path, sha256, status."""
    filename = f"{day:%Y%m%d}.gkg.csv.zip"
    target = archive_dir / filename
    if target.is_file():
        if target.stat().st_size > max_compressed_bytes:
            raise ProviderError(f"Cached {filename} exceeds the configured compressed-file limit; it was left untouched")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        return target, digest, "CACHED"
    url = f"{GDELT_GKG_BASE_URL}/{filename}"
    temp_path: Path | None = None
    try:
        with client.stream("GET", url) as response:
            if response.status_code == 404:
                return None, None, "NOT_PUBLISHED_OR_MISSING"
            response.raise_for_status()
            length = response.headers.get("content-length")
            if length and int(length) > max_compressed_bytes:
                raise ProviderError(f"{filename} exceeds the {max_compressed_bytes // (1024*1024)} MB compressed-file limit")
            archive_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(prefix=filename + ".", suffix=".part", dir=archive_dir, delete=False) as handle:
                temp_path = Path(handle.name)
                digest = hashlib.sha256()
                total = 0
                for chunk in response.iter_bytes():
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_compressed_bytes:
                        raise ProviderError(f"{filename} exceeded the compressed-file safety limit")
                    digest.update(chunk)
                    handle.write(chunk)
        os.replace(temp_path, target)
        return target, digest.hexdigest(), "DOWNLOADED"
    except httpx.HTTPError as exc:
        if temp_path:
            temp_path.unlink(missing_ok=True)
        raise ProviderError(f"GDELT GKG download failed for {filename} ({type(exc).__name__})") from exc
    except Exception:
        if temp_path:
            temp_path.unlink(missing_ok=True)
        raise


def _ingest_gkg_zip(path: Path, day: date, *, max_rows: int, max_facts: int) -> dict[str, Any]:
    seen = inserted = duplicates = relevant = 0
    truncated = False
    try:
        with zipfile.ZipFile(path, "r") as archive:
            members = [item for item in archive.infolist() if not item.is_dir()]
            if len(members) != 1:
                raise ProviderError(f"Unexpected GDELT GKG ZIP layout for {day}: expected one data member")
            member = members[0]
            if member.file_size > GDELT_GKG_MAX_UNCOMPRESSED_BYTES:
                raise ProviderError(f"GDELT GKG {day} exceeds the uncompressed-file safety limit")
            if member.file_size <= 0:
                raise ProviderError(f"GDELT GKG {day} is empty")
            with archive.open(member, "r") as binary, io.TextIOWrapper(binary, encoding="utf-8", errors="replace", newline="") as text_stream:
                reader = csv.reader(text_stream, delimiter="\t", quoting=csv.QUOTE_NONE)
                for fields in reader:
                    seen += 1
                    if seen > max_rows:
                        truncated = True
                        break
                    item = _parse_gkg_v21_row(fields)
                    if not item:
                        continue
                    relevant += 1
                    if inserted >= max_facts:
                        truncated = True
                        break
                    payload = {
                        "provider": "GDELT GKG 2.1", "headline": item["headline"], "url": item["url"],
                        "source_common_name": item["source_common_name"], "themes": item["themes"],
                        "locations": item["locations"], "persons": item["persons"],
                        "organizations": item["organizations"], "all_names": item["all_names"],
                        "gdelt_tone": item["tone"],
                        "gdelt_record_id": item["record_id"],
                        "publication_timestamp_semantics": "GKG_V2_1DATE_SOURCE_REPORTED_PUBLICATION_TIME",
                        "public_availability_semantics": "PUBLIC_TIMESTAMP_DECLARED_FROM_GKG_V2_1DATE_WHEN_NONZERO",
                        "event_time_semantics": "PUBLISHER_PUBLICATION_TIME_PROXY_NOT_UNDERLYING_EVENT_TIME" if item["published_at"] else "GKG_BATCH_TIME_FALLBACK_NOT_UNDERLYING_EVENT_TIME",
                        "gkg_batch_created_at": item["gkg_batch_at"],
                        "market_intelligence": item["market_intelligence"],
                    }
                    result = _record_provider_fact(
                        fact_key="GDELT_GKG:" + item["record_id"], fact_type="NEWS", scope=item["scope"],
                        event_time=item["event_time"], published_at=item["published_at"],
                        public_available_at=item["public_available_at"], source_available_at=None,
                        source_id="gkg:" + item["record_id"],
                        source_name="gdelt_gkg", source_revision=item["record_id"], payload=payload,
                    )
                    inserted += int(result.get("inserted", False))
                    duplicates += int(result.get("deduplicated", False))
    except zipfile.BadZipFile as exc:
        raise ProviderError(f"GDELT GKG archive {path.name} is not a valid ZIP file") from exc
    return {"rows_scanned": min(seen, max_rows), "relevant_rows": relevant,
            "facts_inserted": inserted, "duplicates_ignored": duplicates, "truncated": truncated}


def sync_gdelt_gkg_archive(start_date: str, end_date: str, *, max_days: int = 3,
                           max_compressed_mb: int = 50, max_rows_per_day: int = GDELT_GKG_MAX_ROWS_PER_DAY,
                           max_facts_per_day: int = GDELT_GKG_MAX_FACTS_PER_DAY) -> dict[str, Any]:
    """Import a small, explicitly requested GDELT GKG date window.

    This is intentionally not a background service. Daily source files are
    retained under .data/news/gdelt_gkg/raw for reproducibility.
    """
    start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    today = datetime.now(timezone.utc).date()
    if start > end or end >= today:
        raise ValueError("Choose a valid historical window ending before today (UTC)")
    count = (end - start).days + 1
    if not 1 <= int(max_days) <= GDELT_GKG_MAX_DAYS or count > int(max_days):
        raise ValueError(f"GDELT GKG import is limited to {GDELT_GKG_MAX_DAYS} days per run; split the date window")
    if not 1 <= int(max_compressed_mb) <= 50:
        raise ValueError("max_compressed_mb must be between 1 and 50")
    if not 1 <= int(max_rows_per_day) <= GDELT_GKG_MAX_ROWS_PER_DAY:
        raise ValueError(f"max_rows_per_day must be between 1 and {GDELT_GKG_MAX_ROWS_PER_DAY}")
    if not 1 <= int(max_facts_per_day) <= GDELT_GKG_MAX_FACTS_PER_DAY:
        raise ValueError(f"max_facts_per_day must be between 1 and {GDELT_GKG_MAX_FACTS_PER_DAY}")

    archive_dir = DATA_DIR / "news" / "gdelt_gkg" / "raw"
    total_seen = total_inserted = total_duplicates = total_relevant = 0
    downloaded = cached = missing = truncated_days = 0
    day_results = []
    max_bytes = int(max_compressed_mb) * 1024 * 1024
    with httpx.Client(timeout=httpx.Timeout(60.0, connect=15.0), follow_redirects=True) as client:
        current = start
        while current <= end:
            path, digest, download_state = _download_gkg_archive(client, current, archive_dir, max_bytes)
            if download_state == "NOT_PUBLISHED_OR_MISSING":
                missing += 1
                day_results.append({"date": current.isoformat(), "status": download_state})
                current += timedelta(days=1)
                continue
            if download_state == "DOWNLOADED":
                downloaded += 1
            else:
                cached += 1
            result = _ingest_gkg_zip(path, current, max_rows=int(max_rows_per_day), max_facts=int(max_facts_per_day))
            total_seen += result["rows_scanned"]
            total_inserted += result["facts_inserted"]
            total_duplicates += result["duplicates_ignored"]
            total_relevant += result["relevant_rows"]
            truncated_days += int(result["truncated"])
            day_results.append({"date": current.isoformat(), "status": download_state,
                                "sha256": digest, **result})
            current += timedelta(days=1)

    request = {"start_date": start_date, "end_date": end_date, "max_days": max_days,
               "max_compressed_mb": max_compressed_mb, "max_rows_per_day": max_rows_per_day,
               "max_facts_per_day": max_facts_per_day}
    status = "COMPLETED_WITH_LIMITS" if truncated_days or missing else "COMPLETED"
    sync_id = _store_sync_run("gdelt_gkg", "NEWS", status, request, total_seen,
                              total_inserted, total_duplicates)
    return {"sync_id": sync_id, "provider": "gdelt_gkg", "start_date": start_date,
            "end_date": end_date, "days_requested": count, "days_downloaded": downloaded,
            "days_cached": cached, "days_missing": missing, "rows_scanned": total_seen,
            "relevant_rows": total_relevant, "facts_inserted": total_inserted,
            "duplicates_ignored": total_duplicates, "truncated_days": truncated_days,
            "day_results": day_results,
            "availability_policy": "PUBLIC_INFORMATION_REPLAY_WHEN_PUBLISH_TIME_EXISTS",
            "availability_note": "GKG V2.1DATE is retained as published_at/public_available_at when non-zero. GKGRECORDID batch time is provenance only, not Nexora-observed or source availability. Rows with unknown publication time remain unavailable to strict public replay."}

def import_calendar_csv(content: bytes) -> dict[str, Any]:
    if len(content) > MAX_CALENDAR_CSV_BYTES:
        raise ValueError("Calendar CSV upload is limited to 5 MB")
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Calendar CSV must be UTF-8") from exc
    reader = csv.DictReader(io.StringIO(decoded))
    required = {"event_key", "event_name", "currency", "event_time", "source_id", "source_name"}
    headers = {str(x or "").strip().lower() for x in (reader.fieldnames or [])}
    if not required.issubset(headers):
        raise ValueError("Calendar CSV requires event_key,event_name,currency,event_time,source_id,source_name. Optional: published_at,public_available_at,source_available_at,forecast,actual,previous,unit,revision")
    rows = []
    for line, raw in enumerate(reader, 2):
        if len(rows) >= MAX_CALENDAR_ROWS:
            raise ValueError(f"Calendar CSV is limited to {MAX_CALENDAR_ROWS} rows")
        row = {str(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        try:
            event_time = _dt(row.get("event_time", ""), field=f"line {line} event_time")
            optional_times = {}
            for field in ("published_at", "public_available_at", "source_available_at"):
                optional_times[field] = _dt(row[field], field=f"line {line} {field}") if row.get(field) else None
            if optional_times["public_available_at"] and optional_times["published_at"] and optional_times["public_available_at"] < optional_times["published_at"]:
                raise ValueError("public_available_at cannot precede published_at")
            event_key = row.get("event_key", "")
            source_id, source_name = row.get("source_id", ""), row.get("source_name", "")
            event_name, currency = row.get("event_name", ""), row.get("currency", "").upper()
            if not event_key or not event_name or not currency or not source_id or not source_name:
                raise ValueError("event_key, event_name, currency, source_id and source_name are required")
            revision = int(row.get("revision") or 1)
            if revision < 1:
                raise ValueError("revision must be >= 1")
            payload = {
                "provider": source_name, "event_name": event_name, "currency": currency,
                "forecast": row.get("forecast") or None, "actual": row.get("actual") or None,
                "previous": row.get("previous") or None, "unit": row.get("unit") or None,
                "value_state": "ACTUAL_AND_REVISION" if row.get("actual") else "FORECAST_OR_SCHEDULED",
                "market_intelligence": analyze_market_relevance(event_name, scope=currency),
            }
            rows.append({"fact_key": event_key, "scope": currency, "event_time": event_time,
                         **optional_times, "source_id": source_id, "source_name": source_name,
                         "source_revision": row.get("source_revision") or str(revision),
                         "revision": revision, "payload": payload})
        except Exception as exc:
            raise ValueError(f"Invalid calendar CSV row {line}: {exc}") from exc
    if not rows:
        raise ValueError("Calendar CSV contains no rows")
    # Validate all identities, idempotent repeats and revision sequences before the first insert.
    with db_session() as conn:
        simulated: dict[str, int] = {}
        seen_file_revisions: set[tuple[str, int]] = set()
        for row in rows:
            key, revision = row["fact_key"], row["revision"]
            identity = (key, revision)
            if identity in seen_file_revisions:
                raise ValueError(f"CSV contains duplicate event_key/revision pair: {key} revision {revision}")
            seen_file_revisions.add(identity)
            if key not in simulated:
                found = conn.execute("SELECT MAX(revision) AS n FROM pit_facts WHERE fact_key=?", (key,)).fetchone()["n"]
                simulated[key] = int(found or 0)
            fact_body = {
                "fact_key": key, "fact_type": "ECONOMIC_RELEASE", "scope": row["scope"],
                "event_time": row["event_time"], "published_at": row["published_at"],
                "public_available_at": row["public_available_at"], "source_available_at": row["source_available_at"],
                "source_id": row["source_id"], "source_name": row["source_name"],
                "source_revision": row["source_revision"], "revision": revision, "payload": row["payload"],
            }
            digest = hashlib.sha256(json.dumps(fact_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
            existing = conn.execute("SELECT payload_sha256 FROM pit_facts WHERE fact_key=? AND revision=?", identity).fetchone()
            if existing:
                if existing["payload_sha256"] != digest:
                    raise ValueError(f"Fact {key} revision {revision} already exists with different content")
                continue
            if revision != simulated[key] + 1:
                raise ValueError(f"Fact {key}: expected revision {simulated[key] + 1}, received {revision}")
            simulated[key] = revision
    inserted = duplicates = 0
    for row in rows:
        result = record_fact(fact_key=row["fact_key"], fact_type="ECONOMIC_RELEASE", **{k: v for k, v in row.items() if k != "fact_key"})
        inserted += int(result.get("inserted", False))
        duplicates += int(result.get("deduplicated", False))
    sync_id = _store_sync_run("timestamped_calendar_csv", "ECONOMIC_RELEASE", "COMPLETED",
                              {"filename_bytes_sha256": hashlib.sha256(content).hexdigest(), "rows": len(rows)},
                              len(rows), inserted, duplicates)
    return {"sync_id": sync_id, "rows_received": len(rows), "facts_inserted": inserted,
            "duplicates_ignored": duplicates,
            "availability_note": "Only explicit public_available_at or source_available_at timestamps qualify for those strict replay modes. Missing timestamps remain UNKNOWN."}


def intelligence_summary() -> dict[str, Any]:
    with db_session() as conn:
        counts = {row["fact_type"]: row["n"] for row in conn.execute(
            "SELECT fact_type,COUNT(*) AS n FROM pit_facts GROUP BY fact_type").fetchall()}
        total = conn.execute("SELECT COUNT(*) AS n FROM pit_facts").fetchone()["n"]
        batches = conn.execute("SELECT COUNT(*) AS n FROM intelligence_sync_runs").fetchone()["n"]
        latest = conn.execute("SELECT provider_id,dataset_type,finished_at,status,records_seen,facts_inserted FROM intelligence_sync_runs ORDER BY finished_at DESC LIMIT 10").fetchall()
    return {"total_fact_revisions": total, "by_type": counts, "sync_batches": batches,
            "recent_syncs": [dict(row) for row in latest], "providers": provider_status()}
