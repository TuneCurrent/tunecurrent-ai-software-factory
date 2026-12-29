"""One current incident per signal and immutable bounded measurement summaries."""

import sqlalchemy as sa

from factory.models.jobs import Base
from factory.models.workflows import D, T, col, created, pk

alerts = sa.Table(
    "operational_alerts",
    Base.metadata,
    sa.Column("signal", sa.String(64), primary_key=True),
    col("severity", T),
    col("first_seen", D),
    col("last_seen", D),
    col("occurrences", sa.BigInteger()),
    col("resolved", D, True),
    col("acknowledged", D, True),
)
reports = sa.Table(
    "factory_reports",
    Base.metadata,
    pk(),
    created(),
    col("kind", T),
    col("mode", T),
    col("revision", T),
    col("config", T),
    col("body", T),
    sa.CheckConstraint("octet_length(body)<=65536"),
    sa.Index("ix_factory_reports_kind_created", "kind", "created"),
)
