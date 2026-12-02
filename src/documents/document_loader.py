
# Import required libraries
import os

# Read normal PDF files
from pypdf import PdfReader

# Read Word documents
from docx import Document

# OCR libraries for scanned PDFs
import pytesseract
from pdf2image import convert_from_path


# Tesseract installation location
pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)

# Poppler installation location
POPPLER_PATH = (
    r"C:\Users\Shalini V\Downloads\Release-26.09.0-0"
    r"\poppler-26.09.0\Library\bin"
)


def load_document(file_path):
    """
    Read PDF, scanned PDF, DOCX and TXT files.
    """

    extension = os.path.splitext(file_path)[1].lower()

    # Read PDF documents
    if extension == ".pdf":

        reader = PdfReader(file_path)
        text = ""

        # First try normal PDF text extraction
        for page in reader.pages:
            text += page.extract_text() or ""

        # If no text is found, use OCR
        if not text.strip():

            print("Scanned PDF detected. Running OCR...")

            images = convert_from_path(
                file_path,
                poppler_path=POPPLER_PATH
            )

            for image in images:
                text += pytesseract.image_to_string(image) + "\n"

        return text

    # Read Word documents
    elif extension == ".docx":

        document = Document(file_path)
        text = ""

        for paragraph in document.paragraphs:
            text += paragraph.text + "\n"

        return text

    # Read text files
    elif extension == ".txt":

        with open(file_path, "r", encoding="utf-8") as file:
            return file.read()

    else:
        return "Unsupported file format"
