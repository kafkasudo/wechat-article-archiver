import asyncio
import logging
from pathlib import Path
from typing import Optional

import typer

from . import __version__
from .archive import archive_article
from .config import default_output_root
from .errors import ArchiveError

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="把一篇公开公众号文章保存为 Markdown 和本地图片。",
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.command()
def main(
    url: str = typer.Argument(..., help="公开的 mp.weixin.qq.com/s 文章链接"),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="输出根目录，默认 ~/Downloads/wxmd",
        file_okay=False,
        dir_okay=True,
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help="重新生成已经缓存的同一文章",
    ),
    browser_fallback: bool = typer.Option(
        False,
        "--browser-fallback",
        help="静态正文缺失时允许额外进行一次浏览器加载",
    ),
    verbose: bool = typer.Option(False, "--verbose", help="输出诊断详情"),
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="显示版本",
    ),
) -> None:
    del version
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(levelname)s %(message)s",
    )
    output_root = output or default_output_root()
    try:
        result = asyncio.run(
            archive_article(
                url,
                output_root,
                force=force,
                browser_fallback=browser_fallback,
            )
        )
    except ArchiveError as exc:
        typer.secho(f"[{exc.code.value}] {exc.message}", fg=typer.colors.RED, err=True)
        if verbose and exc.detail:
            typer.echo(f"详情：{exc.detail}", err=True)
        raise typer.Exit(code=exc.exit_code) from exc
    except KeyboardInterrupt as exc:
        typer.echo("已取消。", err=True)
        raise typer.Exit(code=130) from exc
    except Exception as exc:
        typer.secho("程序发生未分类错误。", fg=typer.colors.RED, err=True)
        if verbose:
            typer.echo(repr(exc), err=True)
        raise typer.Exit(code=1) from exc

    if result.cached:
        typer.secho("已使用本地缓存，未请求平台。", fg=typer.colors.YELLOW)
    typer.secho(f"已归档：{result.title}", fg=typer.colors.GREEN)
    if result.account:
        typer.echo(f"公众号：{result.account}")
    typer.echo(f"图片：{result.image_count} 张")
    typer.echo(f"目录：{result.path}")


if __name__ == "__main__":
    app()
