from pathlib import Path
import re
def test_container():
    recipe=Path("Dockerfile").read_text()
    assert re.search(r"FROM python:[^\n]+@sha256:[a-f0-9]{64}\n",recipe)
    assert "USER 10001:10001" in recipe and "HEALTHCHECK" in recipe
    assert Path(".dockerignore").read_text().startswith("**\n")
