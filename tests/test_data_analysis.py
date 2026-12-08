from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from researchmind.api.main import create_app
from researchmind.data_analysis.profile import MAX_ARCHIVE_BYTES, profile_dataset


def test_csv_profile_reports_blanks_duplicates_histogram_and_correlation():
    result = profile_dataset(
        b"Input,Output,Note\n1,2,first\n2,4,second\n3,6,\n3,6,\n", ".csv"
    )
    assert result["rows"] == 4
    assert result["duplicate_rows"] == 1
    assert result["missing_cells"] == 2
    assert result["columns"][0]["statistics"]["median"] == 2.5
    assert sum(item["count"] for item in result["columns"][0]["statistics"]["histogram"]) == 4
    assert result["correlations"] == [{"first": "Input", "second": "Output", "rows": 4, "pearson": 1.0}]


def test_xlsx_profiles_first_sheet_without_evaluating_formulas():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Orders"
    sheet.append(["Value", "Formula"])
    sheet.append([2, "=1+1"])
    sheet.append([4, "=2+2"])
    workbook.create_sheet("Other").append(["Ignored"])
    data = BytesIO()
    workbook.save(data)
    profile = profile_dataset(data.getvalue(), ".xlsx")
    assert profile["worksheet"] == "Orders"
    assert profile["columns"][1]["type"] == "empty"
    assert profile["preview"] == [["2", ""], ["4", ""]]


def test_oversized_decompressed_xlsx_is_rejected():
    payload = BytesIO()
    with ZipFile(payload, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b" " * (MAX_ARCHIVE_BYTES + 1))
    with pytest.raises(ValueError, match="unpacked size limit"):
        profile_dataset(payload.getvalue(), ".xlsx")


def test_dataset_endpoint_requires_session_csrf_and_supported_media(tmp_path):
    app = create_app(tmp_path / "data-test.db")
    with TestClient(app, base_url="http://localhost") as client:
        path = "/api/data/profile"
        files = {"file": ("table.csv", b"A,B\n1,2", "text/csv")}
        assert client.post(path, files=files).status_code == 401
        assert client.post("/api/auth/register", json={
            "username": "researcher", "password": "Disposable-Dataset-Test-28!"
        }).status_code == 200
        assert client.post(path, files=files).status_code == 403
        headers = {"X-CSRF-Token": client.cookies["rm_csrf"]}
        assert client.post(path, files=files, headers=headers).json()["rows"] == 1
        files["file"] = ("table.py", b"print('do not run')", "text/x-python")
        assert client.post(path, files=files, headers=headers).status_code == 415
        files["file"] = ("table.csv", b"Same,same\n1,2", "text/csv")
        assert client.post(path, files=files, headers=headers).status_code == 400
