"""Breast tumor clinical profile endpoints (lesion nature, stage, IHC, pCR, recurrence risk)."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from sqlalchemy import insert

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .auth import Actor, roles
from .contracts import Strict
from .db import engine, now, one, reserve_sqlite_write
from .domain import owned_patient, record, upsert
from .http_guard import JSONInputRoute
from .schema_v8 import breast_clinical_profile
from .schema_v9 import workflow_event
from .db import uid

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
        await conn.execute(insert(workflow_event).values(
            id=uid(), patient_id=str(pid), author_id=actor.id, role=actor.role,
            kind='review', title='医生复核临床档案', created_at=now(),
            detail={'notes': data.clinical_summary, 'lesion_nature': data.lesion_nature,
                    'management_stage': data.management_stage,
                    'clinical_profile': data.model_dump(mode='json')}))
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
