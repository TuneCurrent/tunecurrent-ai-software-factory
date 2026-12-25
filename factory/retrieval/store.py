from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from factory.models.sources import SourceChunk, SourceRevision
from factory.retrieval.embedding import DIM, Embedding
from factory.retrieval.source import Chunk, Revision


@dataclass(frozen=True)
class Match:
    source: Revision
    chunk_id: UUID
    path: str
    start: int
    end: int
    digest: str
    distance: float
    text: str = field(repr=False)


def scope(source: Revision) -> Select[tuple[SourceRevision]]:
    return select(SourceRevision).where(
        SourceRevision.repository == source.repository, SourceRevision.revision == source.sha
    )


def verify(row: SourceRevision, vector: Embedding) -> None:
    if row.model != vector.model or row.dimension != len(vector.values):
        raise ValueError("Embedding space mismatch")


async def index(db: AsyncSession, source: Revision, batch: list[tuple[Chunk, Embedding]]) -> None:
    """Atomic immutable upsert. Replay is safe, conflicting source data rolls back."""
    if not 1 <= len(batch) <= 256:
        raise ValueError("Invalid batch size")
    async with db.begin():
        await db.execute(
            insert(SourceRevision)
            .values(
                repository=source.repository,
                revision=source.sha,
                model=batch[0][1].model,
                dimension=DIM,
            )
            .on_conflict_do_nothing()
        )
        row = (await db.scalars(scope(source).with_for_update())).one()
        for item, vector in batch:
            verify(row, vector)
            stmt = insert(SourceChunk).values(
                source_id=row.id,
                path=item.path,
                ordinal=item.ordinal,
                start_line=item.start,
                end_line=item.end,
                content_hash=item.digest,
                content=item.text,
                embedding=list(vector.values),
            )
            result = await db.scalar(
                stmt.on_conflict_do_update(
                    index_elements=["source_id", "path", "ordinal"],
                    set_={"embedding": stmt.excluded.embedding},
                    where=(SourceChunk.content_hash == item.digest)
                    & (SourceChunk.start_line == item.start)
                    & (SourceChunk.end_line == item.end),
                ).returning(SourceChunk.id)
            )
            if result is None:
                raise ValueError("Conflicting immutable chunk")


async def search(
    db: AsyncSession, source: Revision, query: Embedding, top_k: int = 5
) -> list[Match]:
    if not 1 <= top_k <= 20:
        raise ValueError("Invalid result limit")
    row = await db.scalar(scope(source))
    if row is None:
        return []
    verify(row, query)
    distance = SourceChunk.embedding.cosine_distance(list(query.values)).label("distance")
    stmt = (
        select(SourceChunk, distance)
        .where(SourceChunk.source_id == row.id)
        .order_by(distance, SourceChunk.path, SourceChunk.ordinal)
        .limit(top_k)
    )
    return [
        Match(
            source, c.id, c.path, c.start_line, c.end_line, c.content_hash, float(score), c.content
        )
        for c, score in await db.execute(stmt)
    ]
