"""Revision 0008 application ledger. LangGraph owns a separate schema."""

from typing import Any

import sqlalchemy as sa

from factory.models.jobs import Base
from factory.models.tasks import binding


def col(name: str, kind: sa.types.TypeEngine[Any], nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(name, kind, nullable=nullable)


def pk() -> sa.Column[Any]:
    return sa.Column("id", sa.Uuid(), primary_key=True)


def parent() -> sa.Column[Any]:
    return sa.Column("workflow", sa.Uuid(), sa.ForeignKey("workflow_instances.id"), nullable=False)


def created() -> sa.Column[Any]:
    return sa.Column(
        "created", sa.DateTime(True), nullable=False, server_default=sa.text("clock_timestamp()")
    )


def table(name: str, *fields: sa.schema.SchemaItem) -> sa.Table:
    return sa.Table("workflow_" + name, Base.metadata, pk(), created(), *fields)


T = sa.Text()
U = sa.Uuid()
D = sa.DateTime(True)
instances = table(
    "instances",
    col("job_id", U),
    col("revision_id", U),
    col("digest", sa.String(64)),
    binding(),
    col("task", T),
    col("version", T),
    col("status", T),
    col("updated", D),
    col("seal", T, True),
    col("summary", T, True),
    sa.CheckConstraint("""version='pricing-v1' AND octet_length(task)<4096 AND
 (task::jsonb->>'workflow_id'=id::text AND task::jsonb->>'job_id'=job_id::text AND
 task::jsonb#>>'{revision,id}'=revision_id::text AND
 task::jsonb#>>'{revision,digest}'=digest) IS TRUE"""),
    sa.CheckConstraint("""status in ('created','running','waiting_for_plan_review',
 'waiting_for_patch_review','waiting_for_test_evidence','waiting_for_operator_investigation',
 'failed','cancelled','rejected','completed_review_only','stale')"""),
)
ownership = table(
    "ownership",
    parent(),
    sa.UniqueConstraint("workflow"),
    col("owner", U, True),
    col("epoch", sa.BigInteger()),
    col("expires", D),
    col("heartbeat", D),
    col("acquired", D),
    sa.CheckConstraint("epoch>0"),
)
commands = table(
    "commands",
    parent(),
    col("checkpoint", U),
    col("decision", T),
    col("signature", T),
    col("phase", T),
    col("consumed", D, True),
    sa.CheckConstraint("""phase in ('accepted','applying','applied','rejected','investigation')
 AND octet_length(decision)<4096"""),
)
sa.Index(
    "one_decision",
    commands.c.workflow,
    commands.c.checkpoint,
    unique=True,
    postgresql_where=sa.text("phase <> 'rejected'"),
)
operations = table(
    "operations",
    parent(),
    col("stage", T),
    col("binding", T),
    col("phase", T),
    col("attempt", U),
    col("epoch", sa.BigInteger()),
    col("artifact", U, True),
    col("checksum", T, True),
    col("completed", D, True),
    col("failure", T, True),
    sa.UniqueConstraint("workflow", "stage"),
    sa.CheckConstraint("""phase in ('reserved','dispatched','completed','ambiguous')
 AND (phase <> 'completed' OR (completed IS NOT NULL AND checksum IS NOT NULL))"""),
)
events = table(
    "events",
    parent(),
    col("epoch", sa.BigInteger()),
    col("kind", sa.String(64)),
    col("reference", U, True),
)
TABLES = (instances, ownership, commands, operations, events)
