from typer.testing import CliRunner

from wechat_archiver.cli import app

runner = CliRunner()


def test_cli_rejects_non_wechat_url_before_network():
    result = runner.invoke(app, ["https://example.com/article"])
    assert result.exit_code == 2
    assert "UNSUPPORTED_URL" in result.output


def test_cli_reports_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == "0.2.0"
