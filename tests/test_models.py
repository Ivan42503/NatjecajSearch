import json
from datetime import datetime
from pathlib import Path

from finder.models import Tender

FIX = Path(__file__).parent / "fixtures"

BASE_ROW = {
    "Id": 7,
    "Name": "Izrada aplikacije",
    "ContractingBody": "Grad Umag",
    "EstimatedValue": 50000.0,
    "CPVExtended": "72262000 - Usluge razvoja programske podrške",
    "SubmissionDeadline": "2026-11-15T12:00:00",
    "ProcedureType": "Otvoreni postupak",
    "NoticePublishDate": "2026-10-30T15:33:31.567",
    "PlanItemId": 5,
    "PriorConsultClosingDate": None,
}


def test_from_grid_row_parses_fields():
    row = json.load(open(FIX / "tenders_all.json", encoding="utf-8"))["data"][0]
    t = Tender.from_grid_row(row, "tender")
    assert t.id == row["Id"] and t.cpv == row["CPVExtended"][:8]
    assert t.name == row["Name"] and t.contracting_body == row["ContractingBody"]
    assert t.url == f"https://eojn.hr/tender-eo/{row['Id']}"


def test_zero_value_and_missing_deadline_become_none():
    row = {**BASE_ROW, "EstimatedValue": 0.0, "SubmissionDeadline": None}
    t = Tender.from_grid_row(row, "tender")
    assert t.estimated_value is None and t.deadline is None


def test_consultation_uses_closing_date():
    row = {**BASE_ROW, "PriorConsultClosingDate": "2026-11-06T00:00:00", "SubmissionDeadline": None}
    t = Tender.from_grid_row(row, "consultation")
    assert t.deadline == datetime(2026, 11, 6) and "prior-consultation-eo" in t.url


def test_missing_cpv_is_empty():
    t = Tender.from_grid_row({**BASE_ROW, "CPVExtended": None}, "tender")
    assert t.cpv == "" and t.cpv_label == ""
