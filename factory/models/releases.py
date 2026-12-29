import sqlalchemy as sa

from factory.models.jobs import Base
from factory.models.workflows import D, T, col, created, pk

approvals = sa.Table(
    "release_approvals",
    Base.metadata,
    pk(),
    created(),
    col("kind", T),
    col("body", T),
    col("digest", T),
    col("signature", T),
    col("expires", D),
    col("state", T),
    sa.UniqueConstraint("digest"),
    sa.CheckConstraint("""state in ('pending','approved','rejected',
 'revoked','expired','superseded','consumed')"""),
)
events = sa.Table(
    "release_approval_events",
    Base.metadata,
    pk(),
    created(),
    sa.Column("approval", sa.Uuid, sa.ForeignKey(approvals.c.id), nullable=False),
    col("decision", T),
    col("signature", T),
    sa.UniqueConstraint("approval", "decision"),
)
operations = sa.Table(
    "release_operations",
    Base.metadata,
    pk(),
    created(),
    sa.Column("approval", sa.Uuid, sa.ForeignKey(approvals.c.id), nullable=False, unique=True),
    col("phase", T),
    col("epoch", sa.Integer()),
    col("updated", D),
    col("result", T),
)
probes = sa.Table(
    "maintenance_probes",
    Base.metadata,
    pk(),
    created(),
    col("traceparent", T),
    col("phase", T),
    col("due", D),
    col("attempt", sa.Integer()),
)
