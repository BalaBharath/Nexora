import pytest
from datetime import datetime,timedelta,timezone
from apps.api.app.services.market_data import import_csv_bytes,get_bars

def csv_data():
    rows=['timestamp,open,high,low,close,volume']
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    for i in range(65):
        o=1.10+i*0.0001; c=o+0.00002
        rows.append(f'{(start+timedelta(hours=i)).isoformat()},{o},{c+0.00005},{o-0.00005},{c},10')
    return ('\n'.join(rows)).encode()

def test_import_bars_and_deduplicates(client):
    data=csv_data()
    first=import_csv_bytes(data,'EURUSD','1h')
    second=import_csv_bytes(data,'EURUSD','1h')
    assert first['rows_inserted']==65 and second['rows_inserted']==0
    assert len(get_bars('EURUSD','1h'))==65
    from apps.api.app.core import config
    assert (config.DATA_DIR/first['raw_archive_path']).exists()

def test_rejects_unknown_symbol():
    with pytest.raises(ValueError): import_csv_bytes(csv_data(),'BADPAIR','1h')

def test_invalid_ohlc_rejected():
    bad=b'timestamp,open,high,low,close\n2026-01-01T00:00:00Z,1,0.9,1.1,1.0\n2026-01-01T01:00:00Z,1,1.1,0.9,1.0'
    with pytest.raises(ValueError): import_csv_bytes(bad,'EURUSD','1h')
