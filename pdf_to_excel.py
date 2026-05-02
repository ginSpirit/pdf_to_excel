import re
import sys
from pathlib import Path

import fitz
from PIL import Image
import pytesseract

import pandas as pd


def clean_text(text: str) -> str:
    """
    Keep line breaks and paragraph structure,
    but remove extra spaces and normalize blank lines.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)      # remove trailing spaces before newline
    text = re.sub(r"\n{3,}", "\n\n", text)      # limit huge blank gaps
    text = re.sub(r"[ \t]{2,}", " ", text)      # collapse repeated spaces
    return text.strip()


def page_to_image(page: fitz.Page, zoom: float = 2.5) -> Image.Image:
    """
    Render a PDF page to a PIL image for OCR.
    Higher zoom = better OCR, but slower.
    """
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)

    mode = "RGB" if pix.n < 4 else "RGBA"
    img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
    return img.convert("RGB")


def extract_page_text(page: fitz.Page) -> str:
    """
    Extract text from a page.
    Uses normal PDF text extraction first.
    If the page looks empty or too short, uses OCR.
    """
    # Best effort digital text extraction
    text = page.get_text("text", sort=True)
    text = clean_text(text)

    # If text is too short, likely scanned or poorly embedded
    if len(text) < 30:
        img = page_to_image(page, zoom=2.5)

        # Bangla + English OCR
        ocr_text = pytesseract.image_to_string(
            img,
            lang="ben+eng",
            config="--psm 6"
        )
        text = clean_text(ocr_text)

    return text


def pdf_to_text(pdf_path: str, output_path: str) -> None:
    doc = fitz.open(pdf_path)
    all_pages = []

    for page in doc:
        page_text = extract_page_text(page)

        all_pages.append(page_text if page_text else "[No readable text found on this page]")

    final_text = "".join(all_pages).strip()

    output_path.write_text(final_text, encoding="utf-8")
    print(f"Saved extracted text to: {output_path}")


def text_to_excel(text_path: str, excel_path: str) -> None:
    text = text_path.read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]

    # Chapter
    chapters: List[Dict[int, str]] = []; chapter_id = 1

    # Section
    sections: List[Dict[int, str]] = []; section_id = 1

    # Hadidh
    hadiths: List[Dict[int, str]] = []

    i: int = 0
    while i < len(lines):
        line = lines[i]

        # Chapter
        if line.startswith("অধ্যায়"):
            chapters.append({"id": chapter_id, "name": line})
            chapter_id += 1

        # Hadith
        elif re.match(r"^\[\d+\]", line):
            # get the id form [<id>] and text after it then append to hadiths
            id = re.search(r"^\[(\d+)\]", line)
            if id:
                line_text = line.split("]", 1)[1].strip()

                while i + 1 < len(lines) and lines[i + 1].strip() != "" and not re.match(r"^\[\d+\]", lines[i + 1]):
                    line_text += " " + lines[i + 1].strip()
                    i += 1

                hadiths.append({"id": int(id.group(1)), "text": line_text})

        # Section
        elif not line == "":
            sections.append({"id": section_id, "name": line})
            section_id += 1

        i += 1


    # Create chapters, sections, hadiths DataFrames and save to excel
    df_chapters = pd.DataFrame(chapters)
    df_sections = pd.DataFrame(sections)
    df_hadiths = pd.DataFrame(hadiths)

    with pd.ExcelWriter(excel_path) as writer:
        df_chapters.to_excel(writer, sheet_name="chapters", index=False)
        df_sections.to_excel(writer, sheet_name="sections", index=False)
        df_hadiths.to_excel(writer, sheet_name="hadiths", index=False)

    print(f"Saved extracted data to Excel: {excel_path}")


if __name__ == "__main__":
    pdf_file = Path(sys.argv[1])
    
    # Optional arguments for output Excel and temporary text file names
    excel_file = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("output.xlsx")
    txt_file = Path(f".temp_{sys.argv[3] if len(sys.argv) > 3 else 'output.txt'}")

    # Extract text from PDF and save to temporary text file, then convert to Excel
    pdf_to_text(pdf_file, txt_file)
    text_to_excel(txt_file, excel_file)

    # Clean up temporary text file
    if txt_file.exists():
        txt_file.unlink()