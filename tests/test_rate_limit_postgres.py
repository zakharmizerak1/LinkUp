"""H-10: the shared limiter counts exactly under concurrency on PostgreSQL.

Twenty parallel connections stand in for several uvicorn workers. Every hit must get a distinct
post-increment count, so the limit cannot be overrun by racing requests.
"""
from concurrent.futures import ThreadPoolExecutor

from alembic import command
from sqlalchemy.orm import sessionmaker

from app import security


def test_parallel_hits_from_many_connections_are_counted_exactly(postgres_engine, alembic_config):
    command.upgrade(alembic_config, "head")
    alembic_config.attributes["connection"].commit()
    factory = sessionmaker(bind=postgres_engine)

    def one_hit(_):
        with factory() as db:
            return security.hit(db, "login_pair", "victim@example.com|198.51.100.1")[0]

    with ThreadPoolExecutor(max_workers=20) as pool:
        counts = sorted(pool.map(one_hit, range(40)))
    assert counts == list(range(1, 41))
    rejected = [c for c in counts if c > security.RULES["login_pair"].limit]
    assert len(rejected) == 40 - security.RULES["login_pair"].limit
