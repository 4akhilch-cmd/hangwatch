from typer.testing import CliRunner

from hangwatch.cli import app


def test_lint_missing_path_is_an_error() -> None:
    result = CliRunner().invoke(app, ["lint", "no_such_dir_xyz"])
    assert result.exit_code == 1
    assert "no such file or directory" in result.output
