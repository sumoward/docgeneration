"""Local markup conversion, DOCX mail merge, and PDF export."""

from __future__ import annotations

import argparse
import io
import json
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from mailmerge import MailMerge

INPUT_FORMATS = ("markdown", "html")
TEXT_FORMATS = ("html", "markdown", "rst")
OUTPUT_FORMATS = (*TEXT_FORMATS, "docx")


class DocumentError(Exception):
    """A document could not be generated."""


def _run(program: str, args: list[str], *, data: bytes | None = None) -> bytes:
    executable = shutil.which(program)
    if executable is None:
        raise DocumentError(f"{program} is not on PATH; see the README for setup.")
    try:
        return subprocess.run(
            [executable, *args],
            input=data,
            stdin=subprocess.DEVNULL if data is None else None,
            capture_output=True,
            check=True,
            timeout=60,
        ).stdout
    except subprocess.TimeoutExpired as exc:
        raise DocumentError(f"{program} timed out after 60 seconds.") from exc
    except subprocess.CalledProcessError as exc:
        details = exc.stderr.decode("utf-8", errors="replace").strip()
        message = f"{program} exited with status {exc.returncode}"
        raise DocumentError(f"{message}: {details}" if details else message) from exc


def _convert(text: str, input_type: str, output_type: str) -> bytes:
    if input_type not in INPUT_FORMATS:
        raise DocumentError(f"Unsupported input format: {input_type}")
    if output_type not in OUTPUT_FORMATS:
        raise DocumentError(f"Unsupported output format: {output_type}")
    return _run(
        "pandoc",
        ["--sandbox", f"--from={input_type}", f"--to={output_type}", "-o", "-"],
        data=text.encode("utf-8"),
    )


def _write_new(output: Path, data: bytes) -> None:
    with output.open("xb") as target:
        target.write(data)


def _require_suffix(path: Path, suffix: str) -> None:
    if path.suffix.lower() != suffix:
        raise DocumentError(f"Expected a {suffix} path: {path}")


def merge_docx(template: Path, fields: Path, output: Path) -> None:
    """Fill a DOCX template with string values from a JSON object."""
    _require_suffix(template, ".docx")
    _require_suffix(output, ".docx")
    data = json.loads(fields.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not all(
        isinstance(value, str) for value in data.values()
    ):
        raise DocumentError("Merge data must be a JSON object with string values.")

    content = io.BytesIO()
    with MailMerge(template) as document:
        expected = document.get_merge_fields()
        if not expected:
            raise DocumentError("The template has no Word MERGEFIELD fields.")
        problems = []
        if missing := expected - data.keys():
            problems.append(f"missing fields: {', '.join(sorted(missing))}")
        if unknown := data.keys() - expected:
            problems.append(f"unknown fields: {', '.join(sorted(unknown))}")
        if problems:
            raise DocumentError("; ".join(problems))
        document.merge(**data)
        try:
            document.write(content)
        except KeyError as exc:
            raise DocumentError(
                "The template is missing a required Word part; resave it in Word or Writer."
            ) from exc
    _write_new(output, content.getvalue())


def export_pdf(source: Path, output: Path) -> None:
    """Render a DOCX file with LibreOffice and write a new PDF file."""
    _require_suffix(source, ".docx")
    _require_suffix(output, ".pdf")
    source = source.resolve(strict=True)
    with TemporaryDirectory(prefix="docgeneration-") as directory:
        workspace = Path(directory)
        _run(
            "soffice",
            [
                f"-env:UserInstallation={(workspace / 'profile').as_uri()}",
                "--headless",
                "--convert-to",
                "pdf:writer_pdf_Export",
                "--outdir",
                str(workspace),
                str(source),
            ],
        )
        rendered = workspace / source.with_suffix(".pdf").name
        if not rendered.is_file():
            raise DocumentError(
                "LibreOffice did not produce a PDF; check the DOCX input."
            )
        _write_new(output, rendered.read_bytes())


class DocGen:
    """Compatibility interface for reading and converting markup."""

    def importfile(self, filename: str | Path) -> str:
        return Path(filename).read_text(encoding="utf-8")

    def parseDoc(self, text: str, input_type: str, output_type: str) -> str:
        if output_type not in TEXT_FORMATS:
            raise DocumentError(f"Unsupported text output format: {output_type}")
        return _convert(text, input_type, output_type).decode("utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    convert = commands.add_parser("convert", help="convert UTF-8 markup with Pandoc")
    convert.add_argument("source", type=Path)
    convert.add_argument("output", type=Path)
    convert.add_argument(
        "--from", dest="input_type", choices=INPUT_FORMATS, required=True
    )
    convert.add_argument(
        "--to", dest="output_type", choices=OUTPUT_FORMATS, required=True
    )

    merge = commands.add_parser(
        "merge", help="fill a Word DOCX template with JSON data"
    )
    merge.add_argument("template", type=Path)
    merge.add_argument("fields", type=Path)
    merge.add_argument("output", type=Path)

    pdf = commands.add_parser("pdf", help="export a DOCX to PDF with LibreOffice")
    pdf.add_argument("source", type=Path)
    pdf.add_argument("output", type=Path)

    args = parser.parse_args(argv)
    try:
        if args.command == "convert":
            data = _convert(
                args.source.read_text(encoding="utf-8"),
                args.input_type,
                args.output_type,
            )
            _write_new(args.output, data)
        elif args.command == "merge":
            merge_docx(args.template, args.fields, args.output)
        else:
            export_pdf(args.source, args.output)
    except (
        DocumentError,
        OSError,
        ValueError,
        BadZipFile,
        KeyError,
        SyntaxError,
    ) as exc:
        print(f"docgeneration: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
