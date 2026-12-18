"""Command-line entry point for local checkouts and CI."""

from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

import click

from core.findings import ScanResult
from core.reporting import notices_generator, release_gate_report
from core.scanner import references, scan
from core.taxonomy import PRIVACY_FRAMEWORKS

from .config import reasoning


@click.group()
@click.version_option(package_name="legallens")
def main() -> None:
    """Review a source repository for potential compliance issues."""


def write_report(path: Path, text: str) -> None:
    # Replace the directory entry atomically, never follow a pre-existing report symlink.
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(text)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@main.command("scan")
@click.argument("path", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "--output",
    "-o",
    type=click.Path(file_okay=False, path_type=Path),
    help="Report directory. Defaults to the scanned checkout.",
)
@click.option(
    "--cache-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=lambda: Path.home() / ".cache" / "legallens",
    envvar="LEGALLENS_CACHE",
    help="Trusted local model and index directory.",
)
@click.option(
    "--framework", type=click.Choice(PRIVACY_FRAMEWORKS), default="GDPR", show_default=True
)
@click.option("--live/--local", default=None, help="Use Anthropic or deterministic local review.")
@click.option("--env-file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--exclude", multiple=True, help="Skip a specific checkout-relative directory.")
@click.pass_context
def run(
    ctx: click.Context,
    path: Path,
    output: Path | None,
    cache_dir: Path,
    framework: str,
    live: bool | None,
    env_file: Path | None,
    exclude: tuple[str, ...],
) -> None:
    """Scan PATH and write RELEASE_GATE.md and NOTICES.txt."""
    root = path.resolve()
    target = output or root
    excluded = {(root / name).resolve() for name in exclude}
    if any(folder == root or not folder.is_relative_to(root) for folder in excluded):
        raise click.UsageError("Exclusions must be subdirectories of PATH.")
    model = reasoning(live, env_file)
    try:
        with references(cache_dir, date.today()) as retriever:
            result = scan(root, retriever, model, framework, excluded)
    except Exception as error:
        # A broken model, cache or checkout must never turn into a passing check.
        result = ScanResult(model.mode)
        result.errors.append(
            f"Scan unavailable ({type(error).__name__}). Check the corpus, cache and file permissions."
        )
    try:
        target.mkdir(parents=True, exist_ok=True)
        write_report(target / "NOTICES.txt", notices_generator.render(result))
        write_report(target / "RELEASE_GATE.md", release_gate_report.render(result))
    except OSError:
        click.echo("Could not write the reports.", err=True)
        ctx.exit(2)
    click.echo(
        f"LegalLens {result.status} | {len(result.findings)} review items | "
        f"{len(result.warnings)} warnings | {len(result.errors)} errors"
    )
    ctx.exit(result.exit_code)


if __name__ == "__main__":
    main()
