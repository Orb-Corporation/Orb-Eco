def test_alembic_head_matches_models(tmp_path, monkeypatch):
    import pytest
    pytest.importorskip("alembic")
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect
    root = Path(__file__).resolve().parents[2]
    db = tmp_path / "m.db"
    monkeypatch.setenv("ECO_DATABASE_URL", f"sqlite:///{db}")
    from eco.config import get_settings
    get_settings.cache_clear()
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    command.upgrade(cfg, "head")
    from eco import models  # noqa: F401
    from eco.db import Base
    tables = set(inspect(create_engine(f"sqlite:///{db}")).get_table_names()) - {"alembic_version"}
    assert tables == set(Base.metadata.tables)
    get_settings.cache_clear()
