from html import escape
from io import BytesIO
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from docx.oxml.ns import qn


def _ordered_chapters(project):
    return sorted(project.chapters, key=lambda chapter: chapter.position)


def _palette(template: str) -> tuple[str, str]:
    return {"classic": ("365844", "9B8757"), "spiritual": ("586D52", "A18B5B"), "modern": ("3E5960", "668D88")}.get(template, ("365844", "9B8757"))


def make_docx(project) -> bytes:
    doc = Document()
    chapter_color, cover_color = _palette(project.template)
    doc.styles["Normal"].font.name = "Noto Serif Oriya"
    doc.styles["Normal"].font.size = Pt(15)
    doc.styles["Normal"].paragraph_format.line_spacing = 1.8
    doc.styles["Normal"]._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Noto Serif Oriya")
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(5.83), Inches(8.27)
    section.left_margin = section.right_margin = Inches(0.8)
    title = doc.add_heading(project.title, 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.size = Pt(32)
        run.font.color.rgb = RGBColor.from_string(chapter_color)
        run.font.name = "Noto Serif Oriya"
        run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Noto Serif Oriya")
    p = doc.add_paragraph("କଥାରୁ ପୁସ୍ତକ")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in p.runs:
        run.font.color.rgb = RGBColor.from_string(cover_color)
    for chapter in _ordered_chapters(project):
        doc.add_page_break()
        heading = doc.add_heading(chapter.title, level=1)
        for run in heading.runs:
            run.font.size = Pt(24)
            run.font.color.rgb = RGBColor.from_string(chapter_color)
            run.font.name = "Noto Serif Oriya"
            run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Noto Serif Oriya")
        for block in sorted(chapter.blocks, key=lambda item: item.position):
            paragraph = doc.add_paragraph(block.text)
            paragraph.paragraph_format.line_spacing = 1.8
            paragraph.paragraph_format.space_after = Pt(12)
            for run in paragraph.runs:
                run.font.name = "Noto Serif Oriya"
                run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Noto Serif Oriya")
            sources = [segment for segment in project.segments if segment.id in block.source_segment_ids]
            if sources:
                refs = ", ".join(f"{int(s.start_seconds // 3600):02d}:{int(s.start_seconds % 3600 // 60):02d}:{int(s.start_seconds % 60):02d}" for s in sources)
                note = doc.add_paragraph(f"ଉତ୍ସ ରେକର୍ଡିଂ: {refs}")
                note.paragraph_format.space_after = Pt(9)
                for run in note.runs:
                    run.font.name = "Noto Sans Oriya"
                    run.font.size = Pt(11)
                    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Noto Sans Oriya")
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


def make_epub(project) -> bytes:
    chapters = _ordered_chapters(project)
    segment_by_id = {segment.id: segment for segment in project.segments}
    chapter_color, cover_color = _palette(project.template)
    nav_items = "".join(f'<li><a href="chapter-{index}.xhtml">{escape(ch.title)}</a></li>' for index, ch in enumerate(chapters, 1))
    chapter_files = []
    for index, chapter in enumerate(chapters, 1):
        paragraphs = "".join(
            f"<p>{escape(block.text)}</p>" + (
                "<small>ଉତ୍ସ ରେକର୍ଡିଂ: " + escape(", ".join(
                    f"{int(segment_by_id[item].start_seconds // 3600):02d}:{int(segment_by_id[item].start_seconds % 3600 // 60):02d}:{int(segment_by_id[item].start_seconds % 60):02d}"
                    for item in block.source_segment_ids if item in segment_by_id
                )) + "</small>" if any(item in segment_by_id for item in block.source_segment_ids) else ""
            )
            for block in sorted(chapter.blocks, key=lambda item: item.position)
        )
        chapter_files.append((f"OEBPS/chapter-{index}.xhtml", f'<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" lang="or"><head><title>{escape(chapter.title)}</title><link rel="stylesheet" href="style.css"/></head><body><h1>{escape(chapter.title)}</h1>{paragraphs}</body></html>'))
    title_page = f'<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" lang="or"><head><title>{escape(project.title)}</title><link rel="stylesheet" href="style.css"/></head><body class="title-page"><p>କଥାରୁ ପୁସ୍ତକ</p><h1>{escape(project.title)}</h1><p>ଏକ ଡିଜିଟାଲ ଓଡ଼ିଆ ପୁସ୍ତକ</p></body></html>'
    font_dir = Path(__file__).resolve().parents[1] / "static/fonts"
    font_files = ["NotoSerifOriya.ttf", "NotoSansOriya.ttf", "OFL-serif.txt", "OFL-sans.txt"]
    font_manifest = "".join(f'<item id="font-resource-{i}" href="fonts/{name}" media-type="{"font/ttf" if name.endswith(".ttf") else "text/plain"}"/>' for i, name in enumerate(font_files))
    manifest = font_manifest + '<item id="title-page" href="title.xhtml" media-type="application/xhtml+xml"/>' + "".join(f'<item id="chapter-{i}" href="chapter-{i}.xhtml" media-type="application/xhtml+xml"/>' for i in range(1, len(chapters) + 1))
    spine = '<itemref idref="title-page"/>' + "".join(f'<itemref idref="chapter-{i}"/>' for i in range(1, len(chapters) + 1))
    nav = f'<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="or"><head><title>ସୂଚୀପତ୍ର</title></head><body><nav epub:type="toc"><h1>ସୂଚୀପତ୍ର</h1><ol>{nav_items}</ol></nav></body></html>'
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    package = f'<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="book-id" xml:lang="or"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="book-id">katharu-{escape(project.id)}</dc:identifier><dc:title>{escape(project.title)}</dc:title><dc:language>or</dc:language><dc:creator>କଥାରୁ ପୁସ୍ତକ</dc:creator><meta property="dcterms:modified">{modified}</meta></metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="style" href="style.css" media-type="text/css"/>{manifest}</manifest><spine>{spine}</spine></package>'
    with BytesIO() as stream:
        with ZipFile(stream, "w") as archive:
            archive.writestr("mimetype", "application/epub+zip", compress_type=0)
            archive.writestr("META-INF/container.xml", '<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>', ZIP_DEFLATED)
            archive.writestr("OEBPS/content.opf", package, ZIP_DEFLATED)
            archive.writestr("OEBPS/nav.xhtml", nav, ZIP_DEFLATED)
            archive.writestr("OEBPS/title.xhtml", title_page, ZIP_DEFLATED)
            for name in font_files:
                archive.write(font_dir / name, f"OEBPS/fonts/{name}", ZIP_DEFLATED)
            style = f"body{{font-family:'Noto Serif Oriya',serif;line-height:1.85;margin:8%;color:#{chapter_color}}}h1{{page-break-before:always;color:#{chapter_color}}}.title-page{{text-align:center;padding-top:35%;color:#{cover_color}}}.title-page h1{{page-break-before:auto;color:#{chapter_color}}}small{{display:block;font-family:'Noto Sans Oriya',sans-serif;font-size:.72em;color:#687968;margin-top:.2em;margin-bottom:1.2em}}"
            font_css = "@font-face{font-family:'Noto Serif Oriya';src:url('fonts/NotoSerifOriya.ttf');font-weight:400 700}@font-face{font-family:'Noto Sans Oriya';src:url('fonts/NotoSansOriya.ttf');font-weight:100 900}"
            archive.writestr("OEBPS/style.css", font_css + style, ZIP_DEFLATED)
            for name, content in chapter_files:
                archive.writestr(name, content, ZIP_DEFLATED)
        return stream.getvalue()
