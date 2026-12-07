"""Breast tumor clinical profile endpoints (lesion nature, stage, IHC, pCR, recurrence risk)."""
from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy import insert, select
from pydantic import BaseModel, Field

from .auth import Actor, roles
from .contracts import Strict
from .db import engine, now, one, reserve_sqlite_write
from .domain import fail, owned_patient, record, upsert
from .http_guard import JSONInputRoute
from .schema_v8 import breast_clinical_profile
from .schema_v9 import followup_plan


router = APIRouter(prefix="/v1", tags=["breast profile"], route_class=JSONInputRoute)
Staff = Annotated[Actor, Depends(roles("screener", "clinician", "admin"))]
Review = Annotated[Actor, Depends(roles("clinician", "admin"))]
Patient = Annotated[Actor, Depends(roles("patient"))]

LesionNature = Literal["pending", "benign", "malignant", "excluded"]
ManagementStage = Literal[
    "stage1_assessment",
    "stage2_benign",
    "stage2_malignant",
    "stage3_followup",
    "closed",
]
ReceptorStatus = Literal["positive", "negative", "unknown"]
Her2Status = Literal["0", "1+", "2+", "3+", "positive", "negative", "equivocal", "unknown"]
PcrResponse = Literal["not_applicable", "pending", "pCR", "non_pCR"]
RiskLevel = Literal["low", "medium", "high", "unknown"]


def calculate_recurrence_risk(
    er_status: str | None,
    pr_status: str | None,
    her2_status: str | None,
    ki67_percent: float | None,
    pcr_response: str = "not_applicable"
) -> tuple[str, float]:
    """
    Static rule-based recurrence risk stratification.
    Returns (risk_level, risk_score) where score ranges from 0.0 to 1.0.
    Enum values align with global breast clinical profile schema.
    """
    if not er_status or not pr_status or not her2_status or ki67_percent is None:
        return "unknown", 0.0

    risk_score = 0.0

    if er_status == "negative":
        risk_score += 0.25
    if pr_status == "negative":
        risk_score += 0.15

    if her2_status in ("3+", "positive"):
        risk_score += 0.25

    if ki67_percent >= 30:
        risk_score += 0.2
    elif ki67_percent >= 15:
        risk_score += 0.1

    if pcr_response == "non_pCR":
        risk_score += 0.15
    elif pcr_response == "pCR":
        risk_score -= 0.1

    risk_score = max(0.0, min(1.0, risk_score))

    if risk_score < 0.25:
        risk_level = "low"
    elif risk_score < 0.55:
        risk_level = "medium"
    else:
        risk_level = "high"

    return risk_level, round(risk_score, 3)


def generate_followup_schedule(
    patient_id: str,
    lesion_nature: str,
    recurrence_risk_level: str,
    base_date: datetime
) -> list[dict]:
    """
    Generate standard follow-up plan based on lesion nature and recurrence risk.
    Returns a list of follow-up plan rows ready for database insertion.
    Follows clinical follow-up guidelines for benign and malignant breast lesions.
    """
    schedule = []

    if lesion_nature == "benign":
        intervals = [12, 24, 36] 
        for months in intervals:
            schedule.append({
                "id": str(UUID(int=0)), 
                "patient_id": patient_id,
                "source_encounter_id": None,
                "assessment_id": None,
                "followup_type": "surveillance",
                "scheduled_at": base_date + timedelta(days=months * 30),
                "completed_at": None,
                "status": "planned",
                "summary": f"Routine {months}-month surveillance follow-up",
                "lesion_nature": lesion_nature,
                "recurrence_risk_level": recurrence_risk_level,
            })

    elif lesion_nature == "malignant":
        if recurrence_risk_level == "low":
            intervals = [6, 12, 24, 36, 48, 60] 
        elif recurrence_risk_level == "medium":
            intervals = [3, 6, 9, 12, 18, 24, 36, 48, 60]
        else: 
            intervals = [3, 6, 9, 12, 15, 18, 24, 30, 36, 48, 60]

        for months in intervals:
            schedule.append({
                "id": str(UUID(int=0)),  
                "patient_id": patient_id,
                "source_encounter_id": None,
                "assessment_id": None,
                "followup_type": "post_treatment",
                "scheduled_at": base_date + timedelta(days=months * 30),
                "completed_at": None,
                "status": "planned",
                "summary": f"Post-treatment {months}-month follow-up ({recurrence_risk_level} risk)",
                "lesion_nature": lesion_nature,
                "recurrence_risk_level": recurrence_risk_level,
            })

    for item in schedule:
        item["id"] = str(uuid4())

    return schedule


class BreastProfileIn(Strict):
    lesion_nature: LesionNature = "pending"
    management_stage: ManagementStage = "stage1_assessment"
    er_status: ReceptorStatus | None = None
    er_percent: Annotated[float, Field(ge=0, le=100)] | None = None
    pr_status: ReceptorStatus | None = None
    pr_percent: Annotated[float, Field(ge=0, le=100)] | None = None
    her2_status: Her2Status | None = None
    ki67_percent: Annotated[float, Field(ge=0, le=100)] | None = None
    molecular_subtype: Annotated[str, Field(min_length=1, max_length=32)] | None = None
    pcr_response: PcrResponse = "not_applicable"
    recurrence_risk_score: Annotated[float, Field(ge=0, le=1)] | None = None
    recurrence_risk_level: RiskLevel | None = None
    clinical_summary: Annotated[str, Field(max_length=1000)] = ""


class BreastProfileOut(BreastProfileIn):
    patient_id: UUID
    is_initialized: bool = True
    updated_by: UUID | None = None
    updated_at: datetime | None = None


class FollowupPlanOut(Strict):
    id: UUID
    patient_id: UUID
    source_encounter_id: UUID | None = None
    assessment_id: UUID | None = None
    followup_type: str
    scheduled_at: datetime
    completed_at: datetime | None = None
    status: str
    summary: str
    lesion_nature: LesionNature
    recurrence_risk_level: RiskLevel


def _default_profile(pid: str) -> dict:
    return {
        "patient_id": pid,
        "is_initialized": False,
        "lesion_nature": "pending",
        "management_stage": "stage1_assessment",
        "er_status": None,
        "er_percent": None,
        "pr_status": None,
        "pr_percent": None,
        "her2_status": None,
        "ki67_percent": None,
        "molecular_subtype": None,
        "pcr_response": "not_applicable",
        "recurrence_risk_score": None,
        "recurrence_risk_level": None,
        "clinical_summary": "",
        "updated_by": None,
        "updated_at": None,
    }


@router.get("/patients/me/breast-profile", response_model=BreastProfileOut)
async def read_my_breast_profile(actor: Patient):
    async with engine.begin() as conn:
        await owned_patient(conn, actor, actor.patient_id)
        row = await one(conn, breast_clinical_profile, breast_clinical_profile.c.patient_id == actor.patient_id)
        await record(conn, actor, "view_record", "breast_clinical_profile", actor.patient_id)
    return (dict(row) | {"is_initialized": True}) if row else _default_profile(actor.patient_id)


@router.get("/patients/{pid}/breast-profile", response_model=BreastProfileOut)
async def read_breast_profile(pid: UUID, actor: Staff):
    async with engine.begin() as conn:
        await owned_patient(conn, actor, str(pid))
        row = await one(conn, breast_clinical_profile, breast_clinical_profile.c.patient_id == str(pid))
        await record(conn, actor, "view_record", "breast_clinical_profile", str(pid))
    return (dict(row) | {"is_initialized": True}) if row else _default_profile(str(pid))


@router.put("/patients/{pid}/breast-profile", response_model=BreastProfileOut)
async def upsert_breast_profile(pid: UUID, data: BreastProfileIn, actor: Review):
    values = data.model_dump() | {
        "patient_id": str(pid),
        "updated_by": actor.id,
        "updated_at": now(),
    }
    update_fields = {k: v for k, v in values.items() if k != "patient_id"}
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await owned_patient(conn, actor, str(pid))
        stmt = (
            upsert(conn, breast_clinical_profile)
            .values(**values)
            .on_conflict_do_update(index_elements=["patient_id"], set_=update_fields)
        )
        await conn.execute(stmt)
        await record(
            conn,
            actor,
            "breast_profile_upserted",
            "breast_clinical_profile",
            str(pid),
            lesion_nature=data.lesion_nature,
            management_stage=data.management_stage,
        )
    return values | {"is_initialized": True}


@router.post(
    "/patients/{pid}/followup-plans/generate",
    status_code=201,
    tags=["breast profile"],
    response_model=list[FollowupPlanOut],
)
async def generate_patient_followup(pid: UUID, actor: Review):
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await owned_patient(conn, actor, str(pid))

        profile = await one(
            conn,
            breast_clinical_profile,
            breast_clinical_profile.c.patient_id == str(pid),
        )
        if not profile:
            fail(404, "PROFILE_NOT_FOUND", "Breast clinical profile not initialized for this patient")

        risk_level, risk_score = calculate_recurrence_risk(
            er_status=profile.er_status,
            pr_status=profile.pr_status,
            her2_status=profile.her2_status,
            ki67_percent=profile.ki67_percent,
            pcr_response=profile.pcr_response,
        )

        schedule_rows = generate_followup_schedule(
            patient_id=str(pid),
            lesion_nature=profile.lesion_nature,
            recurrence_risk_level=risk_level,
            base_date=now(),
        )

        if schedule_rows:
            await conn.execute(insert(followup_plan), schedule_rows)

        await record(
            conn,
            actor,
            "followup_plan_generated",
            "followup_plan",
            str(pid),
            lesion_nature=profile.lesion_nature,
            recurrence_risk_level=risk_level,
            plan_count=len(schedule_rows),
        )

    return schedule_rows


@router.get(
    "/patients/{pid}/followup-plans",
    tags=["breast profile"],
    response_model=list[FollowupPlanOut],
)
async def list_patient_followup(pid: UUID, actor: Staff):
    async with engine.begin() as conn:
        await owned_patient(conn, actor, str(pid))
        stmt = (
            select(followup_plan)
            .where(followup_plan.c.patient_id == str(pid))
            .order_by(followup_plan.c.scheduled_at.asc())
        )
        result = await conn.execute(stmt)
        rows = result.fetchall()
        await record(conn, actor, "list_followup_plans", "followup_plan", str(pid))
    return [dict(row) for row in rows]
