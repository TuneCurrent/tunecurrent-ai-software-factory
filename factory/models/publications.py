"""An operator publication is independent of the terminal review workflow."""

import sqlalchemy as sa

from factory.models.jobs import Base
from factory.models.workflows import D, T, col, created, pk

publications = sa.Table(
    "draft_publications",
    Base.metadata,
    pk(),
    created(),
    col("repo_id", sa.BigInteger()),
    col("base_sha", T),
    col("revision", sa.Uuid()),
    col("patch", T),
    col("review", T),
    col("binding", T),
    col("phase", T),
    col("epoch", sa.Integer()),
    col("expires", D),
    col("number", sa.BigInteger(), True),
    sa.UniqueConstraint("repo_id", "base_sha", "revision", "patch"),
    sa.CheckConstraint("epoch between 1 and 5"),
    sa.CheckConstraint("""phase in ('reserved','tree','commit','branch','draft',
 'complete','cancelled','investigate')"""),
    sa.CheckConstraint("(phase='complete') = (number is not null)"),
)
