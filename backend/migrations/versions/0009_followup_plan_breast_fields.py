"""Follow-up plan extended breast tumor fields (revision 0009)."""
from sqlalchemy import CheckConstraint, Column, String, MetaData

from .schema_v8 import schema as previous_schema

schema = MetaData()
for table in previous_schema.sorted_tables:
    table.to_metadata(schema)

followup_plan = schema.tables["followup_plan"]

followup_plan.append_column(
    Column("lesion_nature", String(16), nullable=False, server_default="pending")
)
followup_plan.append_column(
    Column("recurrence_risk_level", String(16), nullable=False, server_default="unknown")
)

followup_plan.append_constraint(
    CheckConstraint("lesion_nature IN ('pending','benign','malignant','excluded')")
)
followup_plan.append_constraint(
    CheckConstraint("recurrence_risk_level IN ('low','medium','high','unknown')")
)

NEW_TABLES = ()
