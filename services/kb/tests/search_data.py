"""A small knowledge base for search tests: cards and chunks with fake vectors."""

from datetime import date
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from src.main import create_app
from src.search.embed import FakeQueryEmbedder, hash_vector
from src.search.engine import vector_literal
from src.search.rerank import OverlapReranker
from src.settings import Settings

from .conftest import TEST_KB_DATABASE_URL

SERVICE_DIR = Path(__file__).resolve().parents[1]

# (card id, name, source, published, niche tags, chunk texts)
CARDS = [
    ("card_notes1", "StudyFlow", "hackernews", date(2026, 11, 20), ["education"],
     ["Students lose lecture notes across five apps and export is slow",
      "StudyFlow syncs notes between laptop and phone in two seconds"]),
    ("card_budget1", "Pennywise", "github", date(2025, 3, 1), ["finance"],
     ["A budget planner for families that tracks groceries"]),
    ("card_zeta1", "Zetaboard", "hackernews", date(2026, 10, 1), ["devtools"],
     ["Zetaboard is a kanban board for small teams of engineers"]),
]  # fmt: skip


def migrate() -> None:
    cfg = Config(str(SERVICE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(SERVICE_DIR / "migrations"))
    cfg.attributes["url"] = TEST_KB_DATABASE_URL
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")


def load(engine: Engine) -> None:
    with engine.begin() as conn:
        for card_id, name, source, published, tags, chunks in CARDS:
            conn.execute(
                text(
                    "INSERT INTO cards (id, name, summary, problem, customer, niche_tags, stage,"
                    " source, url, published_at, fetched_at, text) VALUES (:id, :name, '', '',"
                    " '', :tags, 'launched', :source, :url, :published, :published, :body)"
                ),
                {
                    "id": card_id,
                    "name": name,
                    "tags": tags,
                    "source": source,
                    "url": f"https://{name.lower()}.example.com",
                    "published": published,
                    "body": " ".join(chunks),
                },
            )
            for position, body in enumerate(chunks):
                conn.execute(
                    text(
                        "INSERT INTO chunks (chunk_id, card_id, position, text, embedding,"
                        " published_at, source) VALUES (:chunk_id, :card_id, :position, :body,"
                        " CAST(:vector AS vector), :published, :source)"
                    ),
                    {
                        "chunk_id": f"{card_id}#c{position}",
                        "card_id": card_id,
                        "position": position,
                        "body": body,
                        "vector": vector_literal(hash_vector(body)),
                        "published": published,
                        "source": source,
                    },
                )


def client() -> TestClient:
    settings = Settings.model_validate({"KB_DATABASE_URL": TEST_KB_DATABASE_URL})
    app = create_app(
        settings, ready_checks={}, embedder=FakeQueryEmbedder(), reranker=OverlapReranker()
    )
    return TestClient(app)
