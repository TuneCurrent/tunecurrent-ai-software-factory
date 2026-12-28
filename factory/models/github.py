import sqlalchemy as sa

from factory.models.jobs import Base
from factory.models.workflows import D, T, col, created, pk

github = sa.Table(
    "github_connection",
    Base.metadata,
    pk(),
    created(),
    col("repository", T),
    col("repo_id", sa.BigInteger()),
    col("account", T),
    col("actor", sa.BigInteger()),
    col("status", T),
    col("verified", D),
    col("remaining", sa.Integer(), True),
    col("sha", T),
    col("method", T),
    sa.UniqueConstraint("repository"),
    sa.UniqueConstraint("repo_id"),
)
