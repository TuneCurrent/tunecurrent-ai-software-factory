"""Explicit synthetic fixtures only. No repository reads or model calls."""

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from factory.config.settings import Settings
from factory.database import engine_for
from factory.retrieval.embedding import DIM, FIXTURE, Embedding
from factory.retrieval.source import Revision, chunk
from factory.retrieval.store import index, search


def vector(x: float, y: float) -> Embedding:
    return Embedding(FIXTURE, (x, y) + (0.0,) * (DIM - 2))


async def main() -> None:
    engine = engine_for(Settings())
    primary = Revision("fixtures/factory", "a" * 40)
    sources = [
        primary,
        Revision("fixtures/other", primary.sha),
        Revision(primary.repository, "b" * 40),
    ]
    try:
        async with AsyncSession(engine) as db:
            for source in sources:
                batch = [
                    (
                        chunk("docs/storage.md", b"Database backup\nRestore a saved job.")[0],
                        vector(1, 0),
                    ),
                    (chunk("docs/dashboard.md", b"Choose a theme.")[0], vector(0, 1)),
                ]
                if source != primary:
                    batch = [(chunk("docs/storage.md", b"Isolated example.")[0], vector(1, 0))]
                await index(db, source, batch)
            print("Fixture vectors only | simulated query: restore a job | no semantic inference")
            for source in sources:
                results = await search(db, source, vector(1, 0))
                for hit in results:
                    print(
                        f"{hit.source.repository}@{hit.source.sha} "
                        f"{hit.path}:{hit.start}-{hit.end} {hit.chunk_id} "
                        f"distance={hit.distance:.4f}"
                    )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
