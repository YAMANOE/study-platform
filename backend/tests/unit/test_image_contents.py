"""What the image carries. Nothing here builds it, so this reads the Dockerfile."""

import re
from pathlib import Path

DOCKERFILE = (Path(__file__).resolve().parents[2] / "Dockerfile").read_text()


def test_the_image_carries_the_code_the_scripts_and_the_migrations():
    for line in ("COPY src ./src", "COPY scripts ./scripts", "COPY migrations ./migrations", "COPY alembic.ini ./"):
        assert line in DOCKERFILE


def test_the_image_does_not_run_as_root():
    assert re.search(r"^USER (?!root)\w+$", DOCKERFILE, re.MULTILINE)
