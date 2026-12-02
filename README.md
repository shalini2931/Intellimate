# IntelliMate – AI-Powered Personal Assistant

## 📌 Overview
IntelliMate is an AI-powered personal assistant developed using Python, Streamlit, and Ollama. It provides intelligent conversations, document analysis, resume summarization, voice interaction, and web search through an interactive chat interface.

## ✨ Features
- **AI Chatbot:** Answers general questions using an LLM.
- **Document Upload:** Upload and extract text from PDF documents.
- **Resume Analysis:** Summarizes resumes and answers document-related questions.
- **Voice Interaction:** Supports voice input and text-to-speech responses.
- **Chat History:** Stores previous conversations using SQLite.
- **Web Search:** Retrieves up-to-date information from the internet.
- **Interactive Interface:** User-friendly interface built with Streamlit.

## 🛠️ Technologies Used
- Python
- Streamlit
- Ollama
- SQLite
- PyTesseract
- PDF Processing
- Text-to-Speech
- Speech Recognition

## 📂 Project Structure
```text
IntelliMate/
│
├── app.py
├── chatbot.py
├── requirements.txt
├── data/
├── resumes/
├── src/
└── README.md
```

## ⚙️ Installation and Setup

### 1. Clone the repository
```bash
git clone https://github.com/shalini2931/IntelliMate.git
```

### 2. Navigate to the project folder
```bash
cd IntelliMate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Install and start Ollama
Download Ollama from https://ollama.com/

Pull the required model:
```bash
ollama pull llama3.2
```

### 5. Run the application
```bash
python -m streamlit run app.py
```

## 🎯 Project Objective
To develop an intelligent personal assistant that combines AI-powered conversations, document understanding, voice interaction, and persistent chat history in a single application.

## 👩‍💻 Developed By
**Shalini Venkatesan**

GitHub: [shalini2931](https://github.com/shalini2931)
