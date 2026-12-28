import sqlalchemy as sa

from factory.models.jobs import Base
from factory.models.workflows import D, T, col, created, pk

exports = sa.Table(
    "artifact_exports",
    Base.metadata,
    pk(),
    created(),
    col("source", sa.Uuid()),
    col("workflow", sa.Uuid(), True),
    col("digest", T),
    col("object_key", T),
    col("size", sa.Integer()),
    col("representation", T),
    col("phase", T),
    col("epoch", sa.Integer()),
    col("expires", D),
    col("result", T),
    sa.CheckConstraint(
        "phase in ('uploading','retry','committed','cancelled','investigate')"
        " and epoch between 1 and 3 and size between 1 and 1048576"
    ),
)
objects = sa.Table(
    "artifact_objects",
    Base.metadata,
    sa.Column("object_key", T, primary_key=True),
    col("sha256", T),
    col("bucket", T),
    col("media", T),
    col("retention", T),
    created(),
)
refs = sa.Table(
    "artifact_references",
    Base.metadata,
    pk(),
    sa.Column("operation", sa.Uuid, sa.ForeignKey(exports.c.id), unique=True, nullable=False),
    sa.Column("object_key", T, sa.ForeignKey(objects.c.object_key), nullable=False),
    created(),
)
