# Import PdfReader to read PDF files
from pypdf import PdfReader

# Import Document to read Word files
from docx import Document


# Function to load a resume
def load_resume(file_path):

    # Check whether the file is a PDF
    if file_path.endswith(".pdf"):

        # Open the PDF file
        reader = PdfReader(file_path)

        # Store extracted text
        text = ""

        # Read every page
        for page in reader.pages:
            text += page.extract_text() or ""

        return text

    # Check whether the file is a Word document
    elif file_path.endswith(".docx"):

        # Open the Word document
        document = Document(file_path)

        # Store extracted text
        text = ""

        # Read every paragraph
        for paragraph in document.paragraphs:
            text += paragraph.text + "\n"

        return text

    # If the file is not PDF or DOCX
    else:
        return "Unsupported file format"