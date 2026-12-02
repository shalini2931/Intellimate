
import json
import os

class ConversationMemory:

    def __init__(self):

        self.file_path = "data/chat_history.json"

        self.messages = [
            {
                "role": "system",
                "content": "You are IntelliMate, a helpful personal AI assistant. Give clear, concise answers."
            }
        ]

        self.load_memory()

    # Add new message
    def add_message(self, role, content):

        self.messages.append({
            "role": role,
            "content": content
        })

        self.save_memory()

    # Get conversation history
    def get_messages(self):
        return self.messages

    # Save messages into JSON file
    def save_memory(self):

        with open(self.file_path, "w") as file:
            json.dump(self.messages, file, indent=4)

    # Load previous messages
    def load_memory(self):

        if os.path.exists(self.file_path):

            with open(self.file_path, "r") as file:
                saved_messages = json.load(file)

                self.messages.extend(
                    msg for msg in saved_messages
                    if msg["role"] != "system"
                )

