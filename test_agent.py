"""
Simple test script to demonstrate agent capabilities
"""
import requests
import json
import time

BASE_URL = "http://localhost:8000"

def test_agent():
    print("=" * 60)
    print("Data-Grounded Agent Test")
    print("=" * 60)

    # Step 1: Create session
    print("\n1. Creating test session...")
    response = requests.post(f"{BASE_URL}/test/session/create")
    session_data = response.json()
    session_id = session_data['session_id']
    print(f"✓ Session created: {session_id}")
    print(f"  Expires at: {session_data['expires_at']}")

    # Step 2: Upload input dataset
    print("\n2. Uploading users.csv...")
    with open('examples/users.csv', 'rb') as f:
        files = {'file': f}
        response = requests.post(
            f"{BASE_URL}/test/datasets/upload",
            params={'session_id': session_id, 'dataset_type': 'input'},
            files=files
        )
    result = response.json()
    print(f"✓ Uploaded: {result['dataset_name']}")
    print(f"  Rows: {result['row_count']}, Columns: {len(result['columns'])}")
    print(f"  Columns: {', '.join(result['columns'])}")

    # Step 3: Check status
    print("\n3. Checking session status...")
    response = requests.get(f"{BASE_URL}/test/session/{session_id}/status")
    status = response.json()
    print(f"✓ Status: {status['status']}")
    print(f"  Datasets: {status['dataset_count']}")
    print(f"  Time remaining: {status['time_remaining_minutes']} minutes")

    # Step 4: Ask questions
    questions = [
        "How many users are in each department?",
        "List all users in the Engineering department",
        "Which user has the highest grade (A grade)?",
        "Show me all locations where we have employees"
    ]

    print("\n4. Asking questions...")
    for i, question in enumerate(questions, 1):
        print(f"\n  Question {i}: {question}")
        response = requests.post(
            f"{BASE_URL}/test/chat",
            json={'session_id': session_id, 'message': question}
        )
        result = response.json()
        print(f"  Answer: {result['response']}")
        time.sleep(1)  # Be nice to the API

    print("\n" + "=" * 60)
    print("Test completed successfully!")
    print("=" * 60)
    print(f"\nSession ID: {session_id}")
    print("Session will auto-expire in 2 hours")
    print(f"To manually delete: curl -X DELETE {BASE_URL}/test/session/{session_id}")

if __name__ == "__main__":
    try:
        test_agent()
    except requests.exceptions.ConnectionError:
        print("Error: Could not connect to server.")
        print("Make sure the server is running: python run.py")
    except Exception as e:
        print(f"Error: {e}")
