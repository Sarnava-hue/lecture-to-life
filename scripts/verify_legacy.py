"""Run from backend with DATABASE_URL pointing to an empty disposable PostgreSQL *_legacy_ci database."""

import os
import sys
from pathlib import Path
from statistics import quantiles
from time import perf_counter
from tracemalloc import get_traced_memory, start, stop

import sqlalchemy as sa
from alembic.config import Config
from sqlalchemy.orm import Session

from alembic import command

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))


def benchmark(engine):
    from app.models.lecture_chunk import LectureChunk
    from app.services.rag_service import retrieve_relevant_chunks

    with Session(engine) as db:
        db.execute(sa.text("UPDATE documents SET status='ready' WHERE id=1"))
        previous = 0
        for size in (100, 1000, 10000):
            db.execute(
                sa.insert(LectureChunk),
                [
                    dict(
                        document_id=1,
                        user_id=1,
                        chunk_index=i,
                        segment_id=str(i),
                        text=f"Observation unit{i} records the local depth of the river after rainfall.",
                    )
                    for i in range(previous, size)
                ],
            )
            previous = size
            duration = []
            start()
            for n in range(20):
                index = (size - 1) * n // 19
                before = perf_counter()
                hits = retrieve_relevant_chunks(db, 1, f"unit{index}", 1)
                duration.append((perf_counter() - before) * 1000)
                assert hits and hits[0]["segmentId"] == str(index), (index, hits[:1])
            assert not retrieve_relevant_chunks(db, 1, "glaciers", 1)
            peak = get_traced_memory()[1] // 1024
            stop()
            p95 = quantiles(duration, n=20, method="inclusive")[18]
            print(
                f"{size} chunks, 20/20 exact top hits, 0 unrelated hits, p95 {p95:.1f} ms, Python peak {peak} KiB"
            )
            if p95 > 2000:
                raise RuntimeError("Retrieval exceeded the two-second synthetic smoke budget")
        db.rollback()


def main():
    url = sa.engine.make_url(os.environ["DATABASE_URL"])
    if url.get_backend_name() != "postgresql" or not (url.database or "").endswith("_legacy_ci"):
        raise RuntimeError("Use a dedicated PostgreSQL *_legacy_ci database")
    engine = sa.create_engine(url)
    if sa.inspect(engine).get_table_names():
        raise RuntimeError("The disposable verification database must be empty")
    config = Config("alembic.ini")
    command.upgrade(config, "1d074ad79086")
    with engine.begin() as connection:
        connection.execute(
            sa.text("""
            INSERT INTO users(name, email, password_hash, is_active, created_at)
            SELECT 'Fixture', 'fixture' || n || '@example.invalid', 'disabled', false, now()
            FROM generate_series(1,2) n
        """)
        )
        connection.execute(
            sa.text("""
            INSERT INTO documents(title,original_filename,file_path,file_type,status,
                                   extracted_text,owner_id,created_at,updated_at)
            SELECT 'Water', 'class.txt', 'demo/' || id || '.txt', 'text/plain',
                   'ready', 'River ' || id, id, now(), now() FROM users ORDER BY id
        """)
        )
    command.upgrade(config, "head")
    command.check(config)
    with engine.connect() as connection:
        result = connection.execute(
            sa.text("SELECT user_id,storage_path,extracted_text,title FROM documents ORDER BY id")
        ).all()
        assert result == [
            (1, "demo/1.txt", "River 1", "Water"),
            (2, "demo/2.txt", "River 2", "Water"),
        ], result
    print("Legacy owners, paths, text and titles preserved.")
    benchmark(engine)


if __name__ == "__main__":
    main()
