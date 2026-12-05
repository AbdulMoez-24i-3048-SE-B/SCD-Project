import pytest
from idea_schemas.registry import rubric_set_version


def test_rubric_set_version_uses_the_repo_rubrics():
    label = rubric_set_version()
    assert label.startswith("r") and label != "re3b0c4"


def test_rubric_set_version_fails_without_rubric_files(tmp_path, monkeypatch):
    monkeypatch.setenv("RUBRICS_DIR", str(tmp_path))
    with pytest.raises(FileNotFoundError):
        rubric_set_version()
