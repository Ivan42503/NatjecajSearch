from dataclasses import dataclass
from datetime import datetime

BASE_URL = "https://eojn.hr"


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


@dataclass
class Tender:
    kind: str  # "tender" | "consultation"
    id: int
    name: str
    contracting_body: str
    estimated_value: float | None
    cpv: str
    cpv_label: str
    deadline: datetime | None
    procedure: str
    published: datetime
    plan_item_id: int | None

    @classmethod
    def from_grid_row(cls, row: dict, kind: str) -> "Tender":
        cpv_label = row.get("CPVExtended") or ""
        deadline_field = "PriorConsultClosingDate" if kind == "consultation" else "SubmissionDeadline"
        return cls(
            kind=kind,
            id=row["Id"],
            name=row.get("Name") or "",
            contracting_body=row.get("ContractingBody") or "",
            estimated_value=row.get("EstimatedValue") or None,
            cpv=cpv_label[:8],
            cpv_label=cpv_label,
            deadline=parse_date(row.get(deadline_field)),
            procedure=row.get("ProcedureType") or "",
            published=parse_date(row.get("NoticePublishDate")),
            plan_item_id=row.get("PlanItemId"),
        )

    @property
    def url(self) -> str:
        path = "prior-consultation-eo" if self.kind == "consultation" else "tender-eo"
        return f"{BASE_URL}/{path}/{self.id}"
