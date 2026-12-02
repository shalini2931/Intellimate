

# ==========================================
# INTELLIMATE - PERSONAL AI ASSISTANT
# ==========================================

# Import libraries
import ollama

# Import conversation memory
from src.memory.conversation_memory import ConversationMemory

# Import resume loader
from src.resume.resume_loader import load_resume


# ==========================================
# WELCOME MESSAGE
# ==========================================

print("================================")
print("       Welcome to IntelliMate")
print("================================")

print("Type 'exit' to stop the chatbot.")


# ==========================================
# LOAD RESUME
# ==========================================

# Resume file path
resume_path = "resumes/shalinivenkatesan resume.pdf"

# Extract resume text
resume_text = load_resume(resume_path)


# ==========================================
# DISPLAY EXTRACTED RESUME
# ==========================================

print("\n===== MY RESUME TEXT =====")

if resume_text.strip():
    print(resume_text)
else:
    print("No text extracted from the resume.")

print("\n===== END OF RESUME =====")


# ==========================================
# CONVERSATION MEMORY
# ==========================================

memory = ConversationMemory()


# ==========================================
# ADD RESUME INFORMATION
# ==========================================

memory.add_message(
    "user",
    "Here is my resume information. Use it to answer my questions:\n"
    + resume_text
)

memory.add_message(
    "assistant",
    "I have received your resume information."
)


# ==========================================
# CHATBOT LOOP
# ==========================================

while True:

    user_input = input("\nYou: ")

    if user_input.lower() == "exit":
        print("AI: Goodbye!")
        break

    # Add user question
    memory.add_message("user", user_input)

    # Generate AI response
    stream = ollama.chat(
        model="llama3.2",
        messages=memory.get_messages(),
        stream=True,
        options={
            "num_predict": 200,
            "num_ctx": 4096
        }
    )

    print("\nAI: ", end="", flush=True)

    answer = ""

    for chunk in stream:
        text = chunk["message"]["content"]
        print(text, end="", flush=True)
        answer += text

    print()

    # Save AI response
    memory.add_message("assistant", answer)
