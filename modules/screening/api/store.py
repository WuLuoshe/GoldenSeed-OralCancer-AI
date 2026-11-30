# -*- coding: utf-8 -*-
"""SQLite 存储层：患者档案 + 分诊采集记录。

原型阶段使用 SQLite（文件库），便于本地演示与测试；
后续接入正式数据库时只需替换本文件实现，接口不变。
"""

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        conn = self._conn()
        try:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS patients(
                    patient_code TEXT PRIMARY KEY,
                    age INTEGER, sex TEXT, visit_source TEXT,
                    authorization_status TEXT, data_source_tag TEXT,
                    consent_note TEXT, created_by TEXT, created_at TEXT)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS triage_records(
                    record_id TEXT PRIMARY KEY,
                    patient_code TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    warnings TEXT NOT NULL,
                    field_sources TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT)"""
            )
            conn.commit()
        finally:
            conn.close()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # ---------- 患者档案 ----------
    def add_patient(self, data: dict) -> bool:
        """写入患者档案；已存在则返回 False。"""
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO patients(patient_code, age, sex, visit_source,
                    authorization_status, data_source_tag, consent_note, created_by, created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (data["patient_code"], data.get("age"), data.get("sex"), data.get("visit_source"),
                 data["authorization_status"], data["data_source_tag"], data.get("consent_note"),
                 data.get("created_by"), _now()),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()

    def get_patient(self, patient_code: str) -> dict | None:
        conn = self._conn()
        try:
            row = conn.execute("SELECT * FROM patients WHERE patient_code=?", (patient_code,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    # ---------- 分诊采集记录 ----------
    def add_record(self, patient_code: str, payload: dict, warnings: list, sources: dict) -> str:
        record_id = uuid.uuid4().hex
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO triage_records(record_id, patient_code, payload, warnings,
                    field_sources, status, created_at) VALUES(?,?,?,?,?,?,?)""",
                (record_id, patient_code, json.dumps(payload, ensure_ascii=False),
                 json.dumps(warnings, ensure_ascii=False),
                 json.dumps(sources, ensure_ascii=False), "collected", _now()),
            )
            conn.commit()
            return record_id
        finally:
            conn.close()

    def get_record(self, record_id: str) -> dict | None:
        conn = self._conn()
        try:
            row = conn.execute("SELECT * FROM triage_records WHERE record_id=?", (record_id,)).fetchone()
            return self._row_to_record(row) if row else None
        finally:
            conn.close()

    def list_records(self, patient_code: str | None = None) -> list:
        conn = self._conn()
        try:
            if patient_code:
                rows = conn.execute(
                    "SELECT * FROM triage_records WHERE patient_code=? ORDER BY created_at",
                    (patient_code,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM triage_records ORDER BY created_at").fetchall()
            return [self._row_to_record(r) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["payload"] = json.loads(d["payload"])
        d["warnings"] = json.loads(d["warnings"])
        d["field_sources"] = json.loads(d["field_sources"])
        return d
