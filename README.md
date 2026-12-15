# Docgeneration

Generate documents locally: convert Markdown or HTML, fill Microsoft Word
mail-merge templates with JSON data, and export DOCX files to PDF. No account or
conversion API is needed.

## Install

Use Python 3.10 or later. Install [Pandoc](https://pandoc.org/installing.html)
(3.x) for markup conversion and [LibreOffice Writer](https://www.libreoffice.org/download/download-libreoffice/)
for PDF export. Put `pandoc` and `soffice` on your PATH; neither is required
for DOCX mail merge. For DOCX conversion, use an official Pandoc release
binary with embedded data files. Some distro packages (including Ubuntu
24.04's Pandoc package) store those files separately, where Pandoc's sandbox
cannot read them.

From the repository root:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install .
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

## Use

### Convert markup

```sh
mkdir -p output
docgeneration convert examples/report.md output/report.html --from markdown --to html
docgeneration convert examples/report.md output/report.docx --from markdown --to docx
```

Sources must be UTF-8. Inputs can be `markdown` or `html`; outputs can be
`html` (a fragment), `markdown`, `rst` or `docx`. Pandoc runs with
`--sandbox`, so the converter does not embed images from local files or URLs.
HTML output is not sanitized; do not publish untrusted content as-is.

### Fill a Word template

In Word, insert a mail-merge field named `Name` (an actual `MERGEFIELD`, not
typed placeholder text) and save the template as `template.docx`. Create a
UTF-8 JSON file named `fields.json`:

```json
{"Name": "Avery Example"}
```

```sh
docgeneration merge template.docx fields.json output/letter.docx
```

Provide one string per field. Names are case-sensitive; missing or unknown field
names produce an error. Use an empty string for a deliberately blank field.
Use standalone merge fields: the merge does not recalculate Word `IF` fields,
so a condition that uses a nested merge field can still show its old result
in the generated DOCX or PDF.

### Export a PDF

```sh
docgeneration pdf output/letter.docx output/letter.pdf
```

Use trusted DOCX templates and inputs; the tools are not a security boundary for
hostile documents. PDF rendering uses the fonts available to LibreOffice.
Create the output directory first: commands write new files and refuse to
overwrite an existing path. Use `docgeneration --help` for the command list.

### Migrating from the prototype

`DocGen.importfile()` and `DocGen.parseDoc()` still read and convert UTF-8
markup from Python. Use `docgeneration merge` instead of the hardcoded
`DocGen.mail_merge()` demo, and `docgeneration pdf` instead of the retired
network conversion scripts.

## Development

```sh
python -m pip install -e '.[dev]'
ruff check .
ruff format --check .
python -m unittest discover -s tests -v
```

Tests skip the Pandoc and LibreOffice checks when those executables are missing.
CI installs both so it checks every document workflow.

## Documentation

- [Wiki](https://github.com/sumoward/docgeneration/wiki) — project notes and AI lessons learned. In-repo seed pages are under [`wiki/`](wiki/Home.md) until published to the GitHub wiki.
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Code of Conduct](CODE_OF_CONDUCT.md)
- Licence: MIT — see [`LICENSE`](LICENSE).
