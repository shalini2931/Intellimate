# =====================================================
# INTELLIMATE - GLITTERING AI ASSISTANT
# Persistent chat history powered by SQLite
# =====================================================

import os
import re
import json
import sqlite3
import tempfile
import uuid
import asyncio
from datetime import datetime

import streamlit as st
import ollama
import pyttsx3

try:
    from ddgs import DDGS
except ImportError:
    DDGS = None

try:
    import edge_tts
except ImportError:
    edge_tts = None

from streamlit_mic_recorder import speech_to_text
from src.documents.document_loader import load_document


# =====================================================
# LIVE WEB SEARCH HELPERS
# =====================================================

def question_needs_web_search(question):
    """Detect questions that are likely to need up-to-date information."""
    patterns = [
        r"\btoday\b", r"\bcurrent(?:ly)?\b", r"\bright now\b",
        r"\blatest\b", r"\brecent\b", r"\bnews\b",
        r"\bthis week\b", r"\bthis month\b", r"\b202[5-9]\b",
        r"\bweather\b", r"\bforecast\b", r"\bstock price\b",
        r"\bshare price\b", r"\bexchange rate\b", r"\bprice today\b",
        r"\blive score\b", r"\bwho is the (?:current )?(?:president|prime minister|chief minister)\b",
        r"\byesterday\b", r"\btomorrow\b"
    ]
    return any(re.search(pattern, question, flags=re.IGNORECASE) for pattern in patterns)


def search_web(query, max_results=5):
    """Return a small set of recent web results from DuckDuckGo."""
    if DDGS is None:
        raise RuntimeError(
            "Live web search is not installed. Run: python -m pip install ddgs"
        )

    with DDGS() as search_client:
        raw_results = list(search_client.text(query, max_results=max_results))

    results = []
    for item in raw_results:
        title = (item.get("title") or "").strip()
        url = (item.get("href") or item.get("url") or "").strip()
        snippet = (item.get("body") or item.get("snippet") or "").strip()
        if title and url:
            results.append({
                "title": title,
                "url": url,
                "snippet": snippet
            })
    return results


def format_web_context(results):
    """Prepare sourced search snippets for the local model."""
    if not results:
        return (
            "No usable web search results were found. Be transparent that you "
            "could not verify the latest information. Do not guess."
        )

    chunks = []
    for index, item in enumerate(results, start=1):
        chunks.append(
            f"[{index}] {item['title']}\n"
            f"URL: {item['url']}\n"
            f"Snippet: {item['snippet']}"
        )
    return "\n\n".join(chunks)


# =====================================================
# LANGUAGE + VOICE HELPERS
# =====================================================

def detect_reply_language(text):
    """Detect Tamil-script text; otherwise use English."""
    return "ta" if re.search(r"[\u0B80-\u0BFF]", text or "") else "en"


async def _save_edge_speech(text, voice, output_path):
    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(output_path)


def make_speech_audio(text):
    """
    Create speech in the language used by the assistant's answer.
    Edge TTS provides Tamil and Indian-English voices.
    English has an offline pyttsx3 fallback.
    """
    language = detect_reply_language(text)
    audio_path = None

    try:
        suffix = ".mp3" if edge_tts is not None else ".wav"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp_audio:
            audio_path = temp_audio.name

        if edge_tts is not None:
            voice = (
                "ta-IN-PallaviNeural" if language == "ta"
                else "en-IN-NeerjaNeural"
            )
            asyncio.run(_save_edge_speech(text, voice, audio_path))
            audio_format = "audio/mp3"
        else:
            if language == "ta":
                raise RuntimeError(
                    "Tamil voice output needs Edge TTS. Install it with: "
                    "python -m pip install edge-tts"
                )

            engine = pyttsx3.init()
            engine.save_to_file(text, audio_path)
            engine.runAndWait()
            engine.stop()
            audio_format = "audio/wav"

        with open(audio_path, "rb") as audio_file:
            audio_bytes = audio_file.read()

        return audio_bytes, audio_format

    finally:
        if audio_path and os.path.exists(audio_path):
            try:
                os.remove(audio_path)
            except OSError:
                pass


# =====================================================
# 1. PAGE CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="IntelliMate AI Assistant",
    page_icon="🤖",
    layout="wide"
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "intellimate.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")


# =====================================================
# 2. SQLITE DATABASE
# =====================================================

def get_db_connection():
    connection = sqlite3.connect(DB_PATH, timeout=20)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    with get_db_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS chats (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (chat_id) REFERENCES chats(id)
                    ON DELETE CASCADE
            )
        """)


def create_chat(title="New Chat"):
    chat_id = str(uuid.uuid4())
    now = datetime.now().isoformat(timespec="seconds")

    with get_db_connection() as connection:
        connection.execute(
            """
            INSERT INTO chats (id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (chat_id, title, now, now)
        )

    return chat_id


def get_all_chats():
    with get_db_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, title, created_at, updated_at
            FROM chats
            ORDER BY updated_at DESC
            """
        ).fetchall()

    return [dict(row) for row in rows]


def get_chat_messages(chat_id):
    with get_db_connection() as connection:
        rows = connection.execute(
            """
            SELECT role, content, created_at
            FROM messages
            WHERE chat_id = ?
            ORDER BY id ASC
            """,
            (chat_id,)
        ).fetchall()

    return [dict(row) for row in rows]


def save_message(chat_id, role, content):
    now = datetime.now().isoformat(timespec="seconds")

    with get_db_connection() as connection:
        connection.execute(
            """
            INSERT INTO messages (chat_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (chat_id, role, content, now)
        )
        connection.execute(
            "UPDATE chats SET updated_at = ? WHERE id = ?",
            (now, chat_id)
        )


def update_chat_title(chat_id, title):
    now = datetime.now().isoformat(timespec="seconds")

    with get_db_connection() as connection:
        connection.execute(
            "UPDATE chats SET title = ?, updated_at = ? WHERE id = ?",
            (title, now, chat_id)
        )


initialize_database()


def migrate_legacy_json_history():
    """
    Import the old data/chat_history.json conversation once.
    The old JSON format stores one conversation, not separate chat threads.
    """
    legacy_path = os.path.join(BASE_DIR, "data", "chat_history.json")

    if not os.path.exists(legacy_path):
        return

    with get_db_connection() as connection:
        existing_count = connection.execute(
            "SELECT COUNT(*) FROM chats"
        ).fetchone()[0]

    # Do not import the same old conversation again on later app launches.
    if existing_count > 0:
        return

    try:
        with open(legacy_path, "r", encoding="utf-8") as file:
            old_messages = json.load(file)

        if not isinstance(old_messages, list):
            return

        valid_messages = [
            item for item in old_messages
            if isinstance(item, dict)
            and item.get("role") in ("user", "assistant")
            and isinstance(item.get("content"), str)
        ]

        if not valid_messages:
            return

        first_user_message = next(
            (item["content"].strip() for item in valid_messages
             if item["role"] == "user" and item["content"].strip()),
            ""
        )

        title = first_user_message[:35] or "Imported previous chat"
        if len(first_user_message) > 35:
            title = title.rstrip() + "..."

        imported_chat_id = create_chat(title)

        for item in valid_messages:
            save_message(
                imported_chat_id,
                item["role"],
                item["content"]
            )

    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        # Keep the original JSON file untouched if it cannot be imported.
        return


migrate_legacy_json_history()


# =====================================================
# 3. GLASSMORPHISM + FLOATING BUBBLE DESIGN
# =====================================================

st.markdown("""
<style>
.stApp {
    background:
        radial-gradient(ellipse at 10% 15%, #39216b 0%, transparent 40%),
        radial-gradient(ellipse at 90% 80%, #10366c 0%, transparent 45%),
        linear-gradient(135deg, #080e20, #15102f, #071b35);
    color: white;
}

.block-container {
    position: relative;
    z-index: 1;
    max-width: 1500px;
    padding-top: 1.5rem;
}

.bubble-bg {
    position: fixed;
    inset: 0;
    overflow: hidden;
    pointer-events: none;
    z-index: 0;
}

.bubble {
    position: absolute;
    bottom: -100px;
    border-radius: 50%;
    background: radial-gradient(
        circle at 30% 30%,
        rgba(255,255,255,.8),
        rgba(126,92,255,.2) 45%,
        rgba(40,120,255,.05) 70%
    );
    border: 1px solid rgba(160,150,255,.35);
    box-shadow: 0 0 25px rgba(116,95,255,.4);
    animation: floatBubble linear infinite;
}

.bubble:nth-child(1) {
    width: 35px; height: 35px; left: 10%;
    animation-duration: 13s;
}
.bubble:nth-child(2) {
    width: 65px; height: 65px; left: 25%;
    animation-duration: 18s; animation-delay: 3s;
}
.bubble:nth-child(3) {
    width: 22px; height: 22px; left: 45%;
    animation-duration: 11s; animation-delay: 1s;
}
.bubble:nth-child(4) {
    width: 48px; height: 48px; left: 65%;
    animation-duration: 16s; animation-delay: 5s;
}
.bubble:nth-child(5) {
    width: 30px; height: 30px; left: 85%;
    animation-duration: 12s; animation-delay: 2s;
}
.bubble:nth-child(6) {
    width: 75px; height: 75px; left: 95%;
    animation-duration: 20s; animation-delay: 4s;
}

@keyframes floatBubble {
    0% { transform: translateY(0) translateX(0); opacity: 0; }
    15% { opacity: .8; }
    85% { opacity: .5; }
    100% { transform: translateY(-115vh) translateX(-50px); opacity: 0; }
}

[data-testid="stSidebar"] {
    background: rgba(13, 22, 48, .96);
    border-right: 1px solid rgba(150,150,255,.25);
}

.glass-card {
    background: rgba(23, 35, 68, .72);
    border: 1px solid rgba(150,150,255,.25);
    border-radius: 20px;
    padding: 20px;
    box-shadow: 0 8px 35px rgba(70,70,200,.15);
    backdrop-filter: blur(18px);
}

[data-testid="stChatMessage"] {
    background: rgba(30, 43, 82, .75);
    border: 1px solid rgba(150,150,255,.25);
    border-radius: 18px;
    padding: 15px;
    margin-bottom: 15px;
    box-shadow: 0 5px 25px rgba(75,60,180,.12);
}

.stButton button, .stDownloadButton button,
[data-testid="stFormSubmitButton"] button {
    background: linear-gradient(120deg, #5546d9, #267de8);
    color: white;
    border: 1px solid rgba(180,180,255,.4);
    border-radius: 13px;
    transition: all .3s ease;
}

.stButton button:hover, .stDownloadButton button:hover,
[data-testid="stFormSubmitButton"] button:hover {
    box-shadow: 0 0 22px #7765ff;
    transform: translateY(-2px);
    color: white;
}

.stTextInput input, .stTextArea textarea {
    background: rgba(25,37,70,.9);
    color: white;
    border: 1px solid #6259c9;
    border-radius: 14px;
}

[data-testid="stFileUploader"] {
    background: rgba(30,43,82,.65);
    border: 1px solid rgba(150,150,255,.3);
    border-radius: 16px;
    padding: 12px;
}

/* Stronger, readable text contrast across the whole application */
.stApp, .stApp p, .stApp li, .stApp label,
.stMarkdown, .stMarkdown p, .stMarkdown li,
[data-testid="stChatMessage"] p,
[data-testid="stChatMessage"] li,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] span {
    color: #F4F7FF !important;
}

h1, h2, h3, h4, h5, h6 {
    color: #FFFFFF !important;
    font-weight: 800 !important;
    text-shadow: 0 0 12px rgba(120,100,255,.55);
}

[data-testid="stCaptionContainer"],
.stCaption, small,
[data-testid="stFileUploader"] small {
    color: #D6E2FF !important;
    opacity: 1 !important;
}

/* Make input text, labels and placeholders easy to see */
.stTextInput input, .stTextArea textarea,
[data-testid="stChatInput"] textarea,
[data-baseweb="select"] *,
[data-testid="stFileUploader"] * {
    color: #FFFFFF !important;
}

.stTextInput input::placeholder,
.stTextArea textarea::placeholder,
[data-testid="stChatInput"] textarea::placeholder {
    color: #C7D4F2 !important;
    opacity: 1 !important;
}

.stSelectbox label, .stTextInput label,
.stTextArea label, .stFileUploader label {
    color: #FFFFFF !important;
    font-weight: 700 !important;
}

/* Improve visibility of buttons and chat action labels */
.stButton button, .stDownloadButton button,
[data-testid="stFormSubmitButton"] button {
    color: #FFFFFF !important;
    font-weight: 700 !important;
}

/* Keep muted/help text readable on the dark background */
[data-testid="stWidgetLabel"] p,
[data-testid="stHelp"],
.stAlert p {
    color: #F0F4FF !important;
}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="bubble-bg">
    <span class="bubble"></span><span class="bubble"></span>
    <span class="bubble"></span><span class="bubble"></span>
    <span class="bubble"></span><span class="bubble"></span>
</div>
""", unsafe_allow_html=True)


# =====================================================
# 4. SESSION STATE
# =====================================================

if "active_chat" not in st.session_state:
    existing_chats = get_all_chats()
    if existing_chats:
        st.session_state.active_chat = existing_chats[0]["id"]
    else:
        st.session_state.active_chat = create_chat()

if "document_text" not in st.session_state:
    st.session_state.document_text = ""

if "document_name" not in st.session_state:
    st.session_state.document_name = ""

if "summary" not in st.session_state:
    st.session_state.summary = ""

if "last_voice_text" not in st.session_state:
    st.session_state.last_voice_text = ""


# If the selected chat was deleted or is otherwise unavailable,
# safely select the newest chat or create a fresh one.
available_chats = get_all_chats()
available_ids = {chat["id"] for chat in available_chats}

if st.session_state.active_chat not in available_ids:
    st.session_state.active_chat = (
        available_chats[0]["id"] if available_chats else create_chat()
    )

active_chat_id = st.session_state.active_chat


# =====================================================
# 5. HEADER
# =====================================================

st.markdown("""
<div style="
    padding:15px;
    border-radius:18px;
    background:linear-gradient(110deg,
    rgba(75,55,160,.35),
    rgba(30,100,190,.25));
    border:1px solid rgba(160,150,255,.25);
">
    <h1 style="margin:0;">🤖 IntelliMate</h1>
    <p style="color:#b6c8ed;margin:5px 0 0;">
        Your Personal AI, Document and Voice Assistant ✨
    </p>
</div>
""", unsafe_allow_html=True)

st.write("")


# =====================================================
# 6. LEFT SIDEBAR - PERSISTENT CHAT HISTORY
# =====================================================

with st.sidebar:
    st.markdown("## ✨ IntelliMate")
    st.caption("Your intelligent workspace")
    st.divider()

    if st.button("＋ New Chat", use_container_width=True):
        st.session_state.active_chat = create_chat()
        st.rerun()

    st.markdown("### 💬 Chat History")

    chat_list = get_all_chats()

    if not chat_list:
        st.caption("No conversations yet.")

    for chat in chat_list:
        title = chat["title"]
        button_label = ("▸ " if chat["id"] == active_chat_id else "💬 ") + title

        if st.button(
            button_label,
            key=f"history_{chat['id']}",
            use_container_width=True
        ):
            st.session_state.active_chat = chat["id"]
            st.rerun()

    st.divider()
    st.markdown("### 📁 My Documents")

    uploaded_file = st.file_uploader(
        "Upload PDF, DOCX or TXT",
        type=["pdf", "docx", "txt"],
        key="document_uploader"
    )

    if uploaded_file is not None:
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        file_path = os.path.join(
            UPLOAD_DIR,
            os.path.basename(uploaded_file.name)
        )

        if st.session_state.document_name != uploaded_file.name:
            with open(file_path, "wb") as file:
                file.write(uploaded_file.getbuffer())

            with st.spinner("Reading your document..."):
                try:
                    extracted_text = load_document(file_path)

                    if extracted_text.strip():
                        st.session_state.document_text = extracted_text
                        st.session_state.document_name = uploaded_file.name
                        st.session_state.summary = ""
                        st.success("Document uploaded successfully!")
                    else:
                        st.error("No text could be extracted.")

                except Exception as error:
                    st.error(f"Document error: {error}")

    if st.session_state.document_name:
        st.info(f"📄 {st.session_state.document_name}")

    st.divider()
    st.caption("✨ Powered by Ollama + SQLite")


# =====================================================
# 7. MAIN DASHBOARD
# =====================================================

center, right = st.columns([2.3, 1], gap="large")


# =====================================================
# 8. CENTER - CURRENT CONVERSATION ONLY
# =====================================================

with center:
    st.markdown("## 💬 AI Conversation")
    st.caption("Ask IntelliMate anything. I'm ready to help!")
    st.markdown(
        '<span style="color:#65e5a0;">● Online</span>',
        unsafe_allow_html=True
    )
    st.divider()

    messages = get_chat_messages(active_chat_id)

    if not messages:
        st.markdown("""
        <div class="glass-card">
            <h2>👋 Hello! Welcome to IntelliMate</h2>
            <p>✨ Your personal AI assistant is ready.</p>
            <p>💬 Ask questions and learn new things.</p>
            <p>📄 Upload documents and get summaries.</p>
            <p>🎤 Talk to IntelliMate using your voice.</p>
        </div>
        """, unsafe_allow_html=True)

    for index, message in enumerate(messages):
        role = message["role"]
        content = message["content"]

        if role == "user":
            with st.chat_message("user"):
                st.write(content)

        elif role == "assistant":
            with st.chat_message("assistant"):
                st.write(content)

                col1, col2, col3 = st.columns([1, 1, 1])

                with col1:
                    if st.button(
                        "🔊 Listen",
                        key=f"listen_{active_chat_id}_{index}"
                    ):
                        try:
                            audio_bytes, audio_format = make_speech_audio(content)
                            st.audio(audio_bytes, format=audio_format)
                        except Exception as error:
                            st.error(f"Voice error: {error}")

                with col2:
                    st.download_button(
                        "↗ Share",
                        data=content,
                        file_name="intellimate_answer.txt",
                        mime="text/plain",
                        key=f"share_{active_chat_id}_{index}"
                    )

                with col3:
                    with st.popover("📋 Copy"):
                        st.code(content, language=None)

    st.divider()

    # =================================================
    # 9. MESSAGE INPUT + MICROPHONE
    # =================================================

    st.markdown("### ✍️ Send a Message")

    input_col, mic_col = st.columns([5, 1])

    with input_col:
        with st.form("message_form", clear_on_submit=True):
            user_input = st.text_input(
                "Message",
                placeholder="Ask IntelliMate anything..."
            )
            send_button = st.form_submit_button(
                "➤ Send",
                use_container_width=True
            )

    with mic_col:
        st.caption("🎤 Voice")
        st.caption("Choose the language you are speaking.")
        voice_language = st.selectbox(
            "Speech language",
            options=["English (India)", "தமிழ் (இந்தியா)"],
            index=0,
            key=f"voice_language_{active_chat_id}",
            label_visibility="collapsed"
        )
        recognition_code = (
            "ta-IN" if voice_language == "தமிழ் (இந்தியா)" else "en-IN"
        )
        voice_text = speech_to_text(
            language=recognition_code,
            use_container_width=True,
            just_once=True,
            key=f"voice_{active_chat_id}_{recognition_code}"
        )

    force_web_search = st.checkbox(
        "🌐 Search the web for this question",
        value=False,
        help="Turn this on to search the internet even if your question is not about current information."
    )

    question = None

    if send_button and user_input.strip():
        question = user_input.strip()

    elif voice_text and voice_text.strip():
        cleaned_voice_text = voice_text.strip()
        if cleaned_voice_text != st.session_state.last_voice_text:
            question = cleaned_voice_text
            st.session_state.last_voice_text = cleaned_voice_text

    # =================================================
    # 10. AI RESPONSE
    # =================================================

    if question:
        save_message(active_chat_id, "user", question)

        # Give a new conversation a useful title.
        chat_rows = get_all_chats()
        selected_chat = next(
            (chat for chat in chat_rows if chat["id"] == active_chat_id),
            None
        )

        if selected_chat and selected_chat["title"] == "New Chat":
            title = question.replace("\n", " ").strip()
            if len(title) > 35:
                title = title[:35].rstrip() + "..."
            update_chat_title(active_chat_id, title or "New Chat")

        # Search automatically for time-sensitive questions, or when requested.
        web_results = []
        use_web_search = force_web_search or question_needs_web_search(question)

        if use_web_search:
            try:
                with st.spinner("🌐 Searching the web for current information..."):
                    web_results = search_web(question, max_results=5)
            except Exception as search_error:
                st.warning(
                    "Live web search could not run. "
                    f"Details: {search_error}"
                )

        conversation_messages = get_chat_messages(active_chat_id)
        ollama_messages = [
            {
                "role": "system",
                "content": (
                    "You are IntelliMate, a helpful personal AI assistant. "
                    "Give clear, concise and friendly answers. "
                    "IMPORTANT LANGUAGE RULE: Reply in the same language as the "
                    "latest user message. If the user writes or speaks in Tamil, "
                    "reply naturally in Tamil using Tamil script. If the user "
                    "uses English, reply in English. Do not translate Tamil into "
                    "English unless the user asks you to translate."
                )
            }
        ]

        if use_web_search:
            web_context = format_web_context(web_results)
            ollama_messages.append({
                "role": "system",
                "content": (
                    "LIVE WEB SEARCH was requested for the user's question. "
                    "Use the following search results as evidence for current facts. "
                    "Do not claim information is current unless supported by these "
                    "results. If results are missing or insufficient, say so clearly. "
                    "Cite supporting results in your answer using [1], [2], etc. "
                    "Keep the answer in the same language as the user's latest message.\n\n"
                    + web_context
                )
            })

        ollama_messages.extend([
            {"role": item["role"], "content": item["content"]}
            for item in conversation_messages
            if item["role"] in ("user", "assistant")
        ])

        if st.session_state.document_text:
            document_context = {
                "role": "system",
                "content": (
                    "The user uploaded a document. Use it to answer "
                    "questions about the document. If the answer is not "
                    "available in the document, say so clearly. "
                    "Do not invent information.\n\n"
                    + st.session_state.document_text
                )
            }
            ollama_messages.insert(0, document_context)

        with st.spinner("✨ IntelliMate is thinking..."):
            try:
                response = ollama.chat(
                    model="llama3.2",
                    messages=ollama_messages,
                    options={
                        "num_predict": 300,
                        "num_ctx": 4096
                    }
                )

                answer = response["message"]["content"]

                if use_web_search and web_results:
                    source_lines = ["\n\n**Sources / ஆதாரங்கள்:**"]
                    for source_index, source in enumerate(web_results, start=1):
                        safe_title = source["title"].replace("[", "(").replace("]", ")")
                        source_lines.append(
                            f"{source_index}. [{safe_title}]({source['url']})"
                        )
                    answer += "\n" + "\n".join(source_lines)

                save_message(active_chat_id, "assistant", answer)

            except Exception as error:
                save_message(
                    active_chat_id,
                    "assistant",
                    f"Sorry, an error occurred: {error}"
                )

        st.rerun()


# =====================================================
# 11. RIGHT PANEL - DOCUMENT INFORMATION
# =====================================================

with right:
    st.markdown("## 📄 Document Center")

    if st.session_state.document_name:
        st.markdown(
            f"""
            <div class="glass-card">
                <h3>📁 Current Document</h3>
                <p>{st.session_state.document_name}</p>
                <p style="color:#aabbd5;">Document loaded successfully</p>
            </div>
            """,
            unsafe_allow_html=True
        )

        st.markdown("### 👀 Text Preview")
        st.text_area(
            "Extracted content",
            value=st.session_state.document_text[:1000],
            height=200,
            disabled=True
        )

        st.divider()

        if st.button("✨ Generate Summary", use_container_width=True):
            with st.spinner("Creating summary..."):
                try:
                    result = ollama.chat(
                        model="llama3.2",
                        messages=[
                            {
                                "role": "user",
                                "content": (
                                    "Summarize this document with clear "
                                    "headings and bullet points:\n\n"
                                    + st.session_state.document_text
                                )
                            }
                        ]
                    )
                    st.session_state.summary = result["message"]["content"]

                except Exception as error:
                    st.error(f"Summary error: {error}")

        if st.session_state.summary:
            st.markdown("### 📝 Summary")
            st.write(st.session_state.summary)

            st.download_button(
                "⬇ Download Summary",
                data=st.session_state.summary,
                file_name="document_summary.txt",
                mime="text/plain"
            )

    else:
        st.markdown("""
        <div class="glass-card">
            <h3>📄 Your Documents</h3>
            <p style="color:#b6c8ed;">
                Upload a PDF, Word or text file.
            </p>
            <p>✨ Read documents</p>
            <p>✨ Generate summaries</p>
            <p>✨ Ask questions about files</p>
        </div>
        """, unsafe_allow_html=True)

    st.divider()
    st.markdown("### 🚀 Quick Features")

    st.markdown("""
    <div class="glass-card">
        <p>🤖 AI Chatbot</p>
        <p>📄 Document Reader</p>
        <p>📝 Summarization</p>
        <p>🎤 Voice Assistant</p>
        <p>🧠 Persistent Chat History</p>
    </div>
    """, unsafe_allow_html=True)


# =====================================================
# 12. FOOTER
# =====================================================

st.divider()

st.markdown("""
<div style="text-align:center;color:#aabbd5;padding:10px;">
    ✨ IntelliMate AI Assistant ✨<br>
    AI Chatbot | Document Reader | Voice Assistant | SQLite Chat History
</div>
""", unsafe_allow_html=True)
