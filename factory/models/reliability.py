"""Revision 0010. Permanent cancellation decisions and bounded failure history."""

import sqlalchemy as sa

from factory.models.workflows import D, T, col, parent, table

cancel = table(
    "cancellations",
    parent(),
    col("phase", T),
    sa.UniqueConstraint("workflow"),
    sa.CheckConstraint("phase in ('cancelled','investigate')"),
)
failures = table(
    "failures",
    parent(),
    sa.Column("event", sa.Uuid, sa.ForeignKey("workflow_outbox.id"), nullable=False),
    col("category", T),
    col("attempt", sa.Integer()),
    col("updated", D),
    sa.UniqueConstraint("event", "attempt"),
    sa.CheckConstraint("attempt BETWEEN 1 AND 3"),
)
