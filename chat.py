"""
Interactive CLI Chat with your CSV data
"""
import sys
import asyncio
from pathlib import Path

# Add src to path
sys.path.insert(0, ".")

from src.datasets.upload_handler import upload_handler
from src.datasets.multi_dataset_manager import dataset_manager
from src.datasets.schemas import DatasetType
from src.agent.agent import agent
from src.test_mode.session_manager import session_manager

class CLIChat:
    def __init__(self):
        self.session = None
        self.session_id = None

    async def load_csv(self, csv_path: str):
        """Load CSV and prepare for questions"""
        print("[*] Loading your CSV...")

        # Create session
        self.session = session_manager.create_session()
        self.session_id = self.session.session_id

        # Read file
        with open(csv_path, 'rb') as f:
            file_content = f.read()

        # Mock file object
        class MockFile:
            def __init__(self, content):
                self.content = content
            def read(self):
                return self.content

        mock_file = MockFile(file_content)

        # Upload
        file_path, metadata = upload_handler.handle_upload(
            mock_file,
            Path(csv_path).name,
            DatasetType.INPUT,
            self.session.storage_path
        )

        # Update session
        self.session.uploaded_datasets[metadata.dataset_id] = metadata
        self.session.dataset_count += 1
        session_manager.update_session(self.session)

        # Process datasets
        context = await dataset_manager.process_datasets(
            self.session.uploaded_datasets,
            self.session_id
        )

        self.session.context = context
        session_manager.update_session(self.session)

        # Show info
        print(f"[OK] Loaded: {metadata.name}")
        print(f"   Rows: {metadata.row_count:,}")
        print(f"   Columns: {metadata.column_count}")
        print(f"   Columns: {', '.join([c.name for c in metadata.columns[:10]])}")
        if metadata.column_count > 10:
            print(f"            ... and {metadata.column_count - 10} more")
        print()

    async def chat(self):
        """Start interactive chat"""
        print("=" * 60)
        print("*** Chat with your data")
        print("=" * 60)
        print("Type your questions below. Type 'exit' or 'quit' to end.")
        print("-" * 60)
        print()

        while True:
            try:
                # Get question
                question = input("You: ").strip()

                if not question:
                    continue

                if question.lower() in ['exit', 'quit', 'q']:
                    print("\n*** Goodbye!")
                    break

                # Check if user is providing company name
                if question.lower().startswith('company:'):
                    company_name = question.split(':', 1)[1].strip()
                    agent.set_company_name(self.session_id, company_name)
                    # Clear the awaiting flag
                    from src.agent.conversation_context import get_context
                    conv_context = get_context(self.session_id)
                    conv_context.awaiting_company_name = False
                    print(f"\n[OK] Company name set to: {company_name}")
                    print("You can now ask questions and I'll include industry insights!\n")
                    continue

                # Process question
                print("\n[...] Thinking...\n")
                response = await agent.process_question(question, self.session_id)

                print(f"Agent: {response}")
                print()

            except KeyboardInterrupt:
                print("\n\n*** Goodbye!")
                break
            except Exception as e:
                print(f"\n❌ Error: {e}\n")

async def main():
    # Check for CSV file
    csv_path = "uploads/production/input.csv"

    if not Path(csv_path).exists():
        print(f"❌ CSV not found: {csv_path}")
        print("   Please make sure your input.csv is in uploads/production/")
        return

    # Create chat instance
    chat_client = CLIChat()

    # Load CSV
    await chat_client.load_csv(csv_path)

    # Start chat
    await chat_client.chat()

if __name__ == "__main__":
    asyncio.run(main())
