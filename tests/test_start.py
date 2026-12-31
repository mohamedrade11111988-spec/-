"""Guards against an upload that silently stops the bot and worker from starting."""
from pathlib import Path


def test_container_starts_all_three_processes():
    assert "start.sh" in Path("Dockerfile").read_text()
    script = Path("start.sh").read_text()
    for part in ("alembic upgrade head", "app.bot", "app.worker", "app.main:app"):
        assert part in script
