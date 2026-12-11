import io
import json
import shutil
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

from docgeneration import DocGen, DocumentError, main

WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DOCX_PARTS = {
    "[Content_Types].xml": """
        <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
          <Default Extension="rels"
            ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
          <Override PartName="/word/document.xml"
            ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
          <Override PartName="/word/settings.xml"
            ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
        </Types>""",
    "_rels/.rels": """
        <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Target="word/document.xml"
            Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>
        </Relationships>""",
    "word/_rels/document.xml.rels": """
        <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Target="settings.xml"
            Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings"/>
        </Relationships>""",
    "word/settings.xml": f'<w:settings xmlns:w="{WORD_NS}"/>',
    "word/document.xml": f"""
        <w:document xmlns:w="{WORD_NS}">
          <w:body><w:p>
            <w:fldSimple w:instr=" MERGEFIELD Name ">
              <w:r><w:t>Name</w:t></w:r>
            </w:fldSimple>
          </w:p></w:body>
        </w:document>""",
}


class TestDocGeneration(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory(prefix="docgeneration tests ")
        self.addCleanup(workspace.cleanup)
        self.workspace = Path(workspace.name)
        self.doc1 = DocGen()

    def test_import_file(self):
        text = self.doc1.importfile(Path(__file__).with_name("test.txt"))
        self.assertTrue(text == "TESTstring")
        source = self.workspace / "utf-8.txt"
        source.write_text("résumé", encoding="utf-8")
        self.assertEqual(self.doc1.importfile(source), "résumé")

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_parse_doc(self):
        text = self.doc1.parseDoc("<p>hi</p>", "html", "markdown")
        self.assertEqual(text, "hi\n")
        markup = self.doc1.parseDoc("<p><strong>hi</strong></p>", "html", "markdown")
        rst = self.doc1.parseDoc("# Title", "markdown", "rst")
        html = self.doc1.parseDoc("# Title", "markdown", "html")
        self.assertEqual(markup, "**hi**\n")
        self.assertEqual(rst, "Title\n=====\n")
        self.assertIn(">Title</h1>", html)

    def test_rejects_invalid_formats(self):
        with self.assertRaisesRegex(DocumentError, "Unsupported input format"):
            self.doc1.parseDoc("hi", "plain", "html")
        with self.assertRaisesRegex(DocumentError, "Unsupported text output format"):
            self.doc1.parseDoc("hi", "markdown", "docx")

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc")
    def test_convert_docx(self):
        source = self.workspace / "-report.md"
        source.write_text("# Café", encoding="utf-8")
        output = self.workspace / "sample.docx"
        self.assertEqual(
            main(
                [
                    "convert",
                    str(source),
                    str(output),
                    "--from",
                    "markdown",
                    "--to",
                    "docx",
                ]
            ),
            0,
        )
        self.assertEqual(self.document_text(output), "Café")

    def test_missing_pandoc(self):
        with patch("docgeneration.shutil.which", return_value=None):
            with self.assertRaisesRegex(DocumentError, "pandoc is not on PATH"):
                self.doc1.parseDoc("hi", "markdown", "html")

    def test_convert_docx_explicitly_requests_stdout(self):
        source = self.workspace / "report.md"
        source.write_text("# Report", encoding="utf-8")
        output = self.workspace / "report.docx"
        args = [
            "convert",
            str(source),
            str(output),
            "--from",
            "markdown",
            "--to",
            "docx",
        ]
        with patch("docgeneration._run", return_value=b"document") as run:
            self.assertEqual(main(args), 0)
        self.assertEqual(run.call_args.args[1][-2:], ["-o", "-"])

    def test_merge_docx(self):
        args, output = self.merge_arguments({"Name": "Júlia & Co <example>"})
        self.assertEqual(main(args), 0)
        self.assertEqual(self.document_text(output), "Júlia & Co <example>")

    def test_merge_accepts_utf8_bom(self):
        args, output = self.merge_arguments({"Name": "Júlia"})
        fields = Path(args[2])
        contents = fields.read_text(encoding="utf-8")
        fields.write_text(contents, encoding="utf-8-sig")
        self.assertEqual(main(args), 0)
        self.assertEqual(self.document_text(output), "Júlia")

    def test_merge_rejects_unknown_and_missing_fields(self):
        args, output = self.merge_arguments({"Nmae": "Example"})
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(main(args), 1)
        self.assertIn("missing fields: Name", errors.getvalue())
        self.assertIn("unknown fields: Nmae", errors.getvalue())
        self.assertFalse(output.exists())

    def test_merge_rejects_non_string_values(self):
        args, output = self.merge_arguments({"Name": 42})
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(main(args), 1)
        self.assertIn("JSON object with string values", errors.getvalue())
        self.assertFalse(output.exists())

    def test_does_not_overwrite_existing_output(self):
        args, output = self.merge_arguments({"Name": "Example"})
        output.write_bytes(b"existing content")
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 1)
        self.assertEqual(output.read_bytes(), b"existing content")

    @unittest.skipUnless(shutil.which("soffice"), "requires LibreOffice Writer")
    def test_exports_pdf_from_merged_docx(self):
        args, docx = self.merge_arguments({"Name": "Example"})
        self.assertEqual(main(args), 0)
        pdf = self.workspace / "final.pdf"
        self.assertEqual(main(["pdf", str(docx), str(pdf)]), 0)
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF-"))

    def merge_arguments(self, values):
        template = self.workspace / "template.docx"
        with ZipFile(template, "w") as archive:
            for name, payload in DOCX_PARTS.items():
                archive.writestr(name, payload.strip())
        fields = self.workspace / "fields.json"
        fields.write_text(json.dumps(values), encoding="utf-8")
        output = self.workspace / "merged document.docx"
        return ["merge", str(template), str(fields), str(output)], output

    @staticmethod
    def document_text(docx):
        with ZipFile(docx) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
        return "".join(node.text or "" for node in root.iter(f"{{{WORD_NS}}}t"))


if __name__ == "__main__":
    unittest.main()
