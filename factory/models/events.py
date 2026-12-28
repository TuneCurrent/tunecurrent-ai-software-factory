import sqlalchemy as sa

from factory.models.jobs import Base
from factory.models.workflows import D, T, U, col, created, pk

inbox = sa.Table(
    "github_inbox",
    Base.metadata,
    pk(),
    created(),
    col("semantic", T),
    col("kind", T),
    col("action", T),
    col("repo_id", sa.BigInteger()),
    col("sender", sa.BigInteger()),
    col("number", sa.BigInteger(), True),
    col("sha", T, True),
    col("synthetic", sa.Boolean()),
    col("duplicates", sa.Integer()),
    sa.UniqueConstraint("semantic"),
)
deliveries = sa.Table(
    "github_deliveries",
    Base.metadata,
    pk(),
    created(),
    col("digest", T),
    sa.Column("event", U, sa.ForeignKey(inbox.c.id), nullable=False),
)
outbox = sa.Table(
    "github_outbox",
    Base.metadata,
    sa.Column("event", U, sa.ForeignKey(inbox.c.id), primary_key=True),
    created(),
    col("phase", T),
    col("attempt", sa.Integer()),
    col("due", D),
)
candidates = sa.Table(
    "github_candidates",
    Base.metadata,
    pk(),
    created(),
    sa.Column("event", U, sa.ForeignKey(inbox.c.id), nullable=False, unique=True),
    col("status", T),
    sa.CheckConstraint("status='pending_review'"),
)
