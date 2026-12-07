"""Local demo enrolment and authenticated patient/staff workflow persistence."""
import base64
import os
import json
from pathlib import Path
import secrets
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Request
from pydantic import Field
from sqlalchemy import insert, select, update
from .auth import Actor, account_id, hash_portal_password, login, principal, rate_limit_login, STAFF_PASSWORDS
from .contracts import Strict
from .db import engine, now, one, uid
from .domain import fail, owned_patient, patient_access, record
from .schema_v1 import patient
from .schema_v4 import portal_account
from .schema_v8 import breast_clinical_profile
from .schema_v9 import workflow_event
from .breast_routes import _default_profile

router = APIRouter(prefix='/v1', tags=['breast workflow'])
Current = Annotated[Actor, Depends(principal)]

class DemoIn(Strict):
    role: Literal['patient', 'clinician', 'screener']
    scenario: Literal['benign', 'malignant'] = 'benign'

@router.post('/demo-session')
async def demo_session(data: DemoIn, request: Request):
    if os.getenv('LOCAL_WORKFLOW_DEMO') != '1' or request.client.host not in {'127.0.0.1', '::1'}:
        fail(403, 'FORBIDDEN', 'Local workflow demo is disabled')
    origin = request.headers.get('origin')
    if origin and origin not in {'http://127.0.0.1:5173', 'http://localhost:5173', 'http://127.0.0.1:4173'}:
        fail(403, 'FORBIDDEN', 'Origin is not permitted')
    await rate_limit_login(request.client.host)
    async with engine.begin() as conn:
        templates = json.loads((Path(__file__).resolve().parents[2] / 'docs' / 'demo-cases-breast-v1.json').read_text(encoding='utf-8'))['cases']
        template = next(item['patient'] for item in templates if item['breast_profile']['lesion_nature'] == data.scenario)
        query = select(patient).where(patient.c.is_simulated.is_(True), patient.c.age == template['age']).order_by(patient.c.created_at)
        people = (await conn.execute(query)).mappings().all()
        person = next((item for item in people if item.risk_factors == template['risk_factors']), None)
        if not person:
            fail(409, 'NOT_READY', 'Run the breast demo seed command first')
        if data.role == 'patient':
            username = 'pt_' + secrets.token_hex(12)
            password = secrets.token_urlsafe(28)
            existing = await one(conn, portal_account, portal_account.c.patient_id == person.id)
            hashed = await hash_portal_password(password)
            if existing:
                username = existing.username
                await conn.execute(update(portal_account).where(portal_account.c.id == existing.id).values(password_hash=hashed))
            else:
                await conn.execute(insert(portal_account).values(id=uid(), patient_id=person.id,
                    username=username, password_hash=hashed, created_at=now()))
        else:
            username = data.role
            password = STAFF_PASSWORDS[username]
    token = await login(username, password)
    return {'access_token': token, 'role': data.role, 'patient_id': person.id, 'demo': True}

@router.get('/workflow/me')
async def me(actor: Current):
    return {'role': actor.role, 'patient_id': actor.patient_id, 'demo': os.getenv('LOCAL_WORKFLOW_DEMO') == '1'}

@router.get('/workflow/patients')
async def patients(actor: Current):
    async with engine.begin() as conn:
        rows = (await conn.execute(select(patient).where(patient.c.is_simulated.is_(True), *patient_access(actor)).order_by(patient.c.created_at))).mappings().all()
        result = []
        for person in rows:
            profile = await one(conn, breast_clinical_profile, breast_clinical_profile.c.patient_id == person.id)
            result.append({'id': person.id, 'age': person.age, 'sex': person.sex,
                'profile': dict(profile) if profile else _default_profile(person.id)})
        return result

@router.get('/workflow/patients/{pid}')
async def detail(pid: UUID, actor: Current):
    from .main import read_timeline
    async with engine.begin() as conn:
        person = await owned_patient(conn, actor, str(pid))
        profile = await one(conn, breast_clinical_profile, breast_clinical_profile.c.patient_id == str(pid))
        events = (await conn.execute(select(workflow_event).where(workflow_event.c.patient_id == str(pid)).order_by(workflow_event.c.created_at, workflow_event.c.id))).mappings().all()
        timeline = await read_timeline(conn, person)
        await record(conn, actor, 'view_record', 'patient', str(pid), section='breast_workflow')
        return {'patient': {key: value for key, value in dict(person).items() if key != 'owner_id'},
            'profile': dict(profile) if profile else _default_profile(str(pid)),
            'events': [dict(event) for event in events], 'timeline': timeline}

class EventIn(Strict):
    kind: Literal['symptom', 'document', 'treatment', 'followup_plan', 'feedback', 'review', 'message', 'appointment', 'appointment_cancel', 'task_complete']
    title: Annotated[str, Field(min_length=1, max_length=120)]
    notes: Annotated[str, Field(max_length=2000)] = ''
    date: datetime | None = None
    pain: Annotated[int, Field(ge=0, le=10)] | None = None
    related_id: UUID | None = None
    filename: Annotated[str, Field(max_length=120)] = ''
    mime: Literal['image/png', 'image/jpeg', 'application/pdf'] | None = None
    content: Annotated[str, Field(max_length=720000)] = ''

@router.post('/workflow/patients/{pid}/events', status_code=201)
async def create_event(pid: UUID, data: EventIn, actor: Current):
    physician = {'treatment', 'followup_plan', 'review', 'task_complete'}
    if data.kind in physician and actor.role not in {'clinician', 'admin'}:
        fail(403, 'FORBIDDEN', 'Only authorized doctors can maintain clinical plans')
    if data.kind == 'document' and not data.content:
        fail(422, 'VALIDATION_ERROR', 'Please attach a report or image')
    if data.content:
        try:
            binary = base64.b64decode(data.content, validate=True)
        except ValueError:
            fail(422, 'INVALID_IMAGE', 'Invalid file encoding')
        valid = (data.mime == 'image/png' and binary.startswith(b'\x89PNG\r\n\x1a\n')) or (data.mime == 'image/jpeg' and binary.startswith(b'\xff\xd8\xff')) or (data.mime == 'application/pdf' and binary.startswith(b'%PDF-'))
        if not valid or len(binary) > 512 * 1024:
            fail(422, 'INVALID_IMAGE', 'File must be a matching PNG, JPEG or PDF, up to 512 KB')
    async with engine.begin() as conn:
        await owned_patient(conn, actor, str(pid))
        if data.related_id:
            related = await one(conn, workflow_event, workflow_event.c.id == str(data.related_id), workflow_event.c.patient_id == str(pid))
            if not related:
                fail(404, 'NOT_FOUND', 'Related record not accessible')
            expected = {'appointment_cancel': 'appointment', 'feedback': 'followup_plan', 'task_complete': 'feedback'}
            if data.kind in expected and related.kind != expected[data.kind]:
                fail(409, 'NOT_READY', 'Related event type does not match')
        if data.kind == 'followup_plan' and not data.date:
            fail(422, 'VALIDATION_ERROR', 'A follow-up date is required')
        item = {'id': uid(), 'patient_id': str(pid), 'author_id': actor.id, 'role': actor.role,
            'kind': data.kind, 'title': data.title.strip(), 'detail': data.model_dump(mode='json', exclude={'kind', 'title'}), 'created_at': now()}
        if not item['title']:
            fail(422, 'VALIDATION_ERROR', 'A title is required')
        await conn.execute(insert(workflow_event).values(**item))
        await record(conn, actor, 'breast_workflow_event', 'patient', str(pid), event_id=item['id'], event_kind=data.kind)
        return item

@router.get('/workflow/patients/{pid}/files/{event_id}')
async def download(pid: UUID, event_id: UUID, actor: Current):
    from fastapi.responses import Response
    async with engine.connect() as conn:
        await owned_patient(conn, actor, str(pid))
        event = await one(conn, workflow_event, workflow_event.c.patient_id == str(pid), workflow_event.c.id == str(event_id))
        if not event or not event.detail.get('content'):
            fail(404, 'NOT_FOUND', 'Attachment not accessible')
        return Response(base64.b64decode(event.detail['content']), media_type=event.detail['mime'],
            headers={'Content-Disposition': 'attachment', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
