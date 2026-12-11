import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from collect_soilvision_metrics import add_instance,render_collection,atomic_write

RAW="""# TYPE soilvision_process_uptime_seconds gauge
soilvision_process_uptime_seconds 1.2
soilvision_model_state{state="experimental"} 1
soilvision_upload_slots 2
"""


def test_instance_and_failure_replacement(tmp_path):
    app=add_instance(RAW,"staging")
    assert 'soilvision_model_state{state="experimental",soilvision_instance="staging"} 1' in app
    assert 'soilvision_upload_slots{soilvision_instance="staging"} 2' in app
    path=tmp_path/"soilvision_staging.prom"
    atomic_write(path,render_collection("staging",100,app))
    assert 'soilvision_collector_up{soilvision_instance="staging"} 1' in path.read_text()
    atomic_write(path,render_collection("staging",101))
    data=path.read_text()
    assert 'soilvision_collector_up{soilvision_instance="staging"} 0' in data
    assert 'soilvision_collector_timestamp_seconds{soilvision_instance="staging"} 101' in data
    assert "soilvision_model_state" not in data
    assert list(tmp_path.iterdir())==[path]


def test_reject_invalid_metrics():
    for value in ("bad",RAW+"unknown 1\n",RAW+"soilvision_x NaN\n"):
        with pytest.raises(ValueError):
            add_instance(value,"pilot")
