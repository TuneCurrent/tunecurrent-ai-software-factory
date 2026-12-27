"""Revision 0009. Redis carries references to signed PostgreSQL intents."""

import sqlalchemy as sa

from factory.models.jobs import Base
from factory.models.workflows import D, T, U, col, created, parent, pk, table

COUNT = sa.Integer()
outbox = table(
    "outbox",
    parent(),
    col("message", U),
    col("body", T),
    col("signature", T),
    col("phase", T),
    col("attempts", COUNT),
    col("eligible", D),
    col("published", D, True),
    col("claim", U, True),
    col("failure", T, True),
    sa.UniqueConstraint("message"),
    sa.CheckConstraint("attempts between 0 and 3 AND octet_length(body)<=2048"),
    sa.CheckConstraint("""phase in ('pending','publishing','published','done','failed',
 'cancelled','investigate','retry','exhausted')"""),
)
deliveries = table(
    "deliveries",
    parent(),
    sa.Column("event", sa.Uuid, sa.ForeignKey("workflow_outbox.id"), nullable=False),
    col("worker", U),
    col("epoch", sa.BigInteger(), True),
    col("outcome", T),
    col("finished", D, True),
)
inference = sa.Table(
    "factory_inference",
    Base.metadata,
    pk(),
    created(),
    col("phase", T),
    col("finished", D, True),
    sa.CheckConstraint("phase in ('active','ambiguous','done')"),
)
sa.Index(
    "single_inference", inference.c.phase, unique=True, postgresql_where=sa.text("phase='active'")
)
workers = sa.Table(
    "factory_workers", Base.metadata, pk(), created(), col("heartbeat", D), col("stopped", D, True)
)
TABLES = (outbox, deliveries, inference, workers)
