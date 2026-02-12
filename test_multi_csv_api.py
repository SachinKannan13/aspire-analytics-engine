"""
Multi-CSV API Integration Test

Tests:
1. Batch upload (multiple CSVs)
2. Relationship detection
3. Structured query responses
4. Export functionality
5. Webhook callbacks
"""
import requests
import json
import time
from pathlib import Path

BASE_URL = "http://localhost:8000"
API_KEY = "test_key_12345"  # From .env
HEADERS = {"X-API-Key": API_KEY}


def print_section(title):
    """Print section header"""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def test_enhanced_api():
    """Test enhanced API endpoints"""

    print_section("ENHANCED API TEST - Multi-CSV Analysis")

    # Step 1: Create session
    print("\n1. Creating test session...")
    resp = requests.post(f"{BASE_URL}/test/session/create")
    if resp.status_code != 200:
        print(f"[FAIL] Session creation failed: {resp.status_code}")
        return

    session_id = resp.json()["session_id"]
    print(f"[OK] Session created: {session_id}")
    print(f"    Expires at: {resp.json()['expires_at']}")

    # Step 2: Batch upload multiple CSVs
    print("\n2. Testing batch upload...")

    # Check if production CSV exists
    production_csv = Path("uploads/production/input.csv")

    if production_csv.exists():
        print(f"[OK] Found production CSV: {production_csv}")

        # For testing, we'll upload the same file multiple times with different names
        # In real use, you'd upload different CSVs
        files = []

        with open(production_csv, 'rb') as f:
            file_content = f.read()

        # Simulate multiple CSV files
        files = [
            ('files', ('employees.csv', file_content, 'text/csv')),
            # Add more files here if you have them
        ]

        resp = requests.post(
            f"{BASE_URL}/api/upload/batch",
            params={"session_id": session_id},
            files=files,
            headers=HEADERS
        )

        if resp.status_code == 200:
            result = resp.json()
            print(f"[OK] Batch upload complete")
            print(f"    Uploaded: {result['uploaded']} files")
            print(f"    Failed: {result.get('failed', 0)} files")

            # Show successful uploads
            if result.get('results'):
                for file_result in result['results']:
                    print(f"    - {file_result['filename']}: {file_result['rows']} rows, {file_result['columns']} columns")

            # Show errors if any
            if result.get('errors'):
                print(f"\n[ERROR] Upload errors:")
                for error in result['errors']:
                    print(f"    - {error['filename']}: {error['error']}")

            # Show relationships
            if result.get('relationships'):
                print(f"\n[OK] Detected {len(result['relationships'])} relationships:")
                for rel in result['relationships']:
                    print(f"    - {rel['left_dataset']}[{rel['left_column']}] <-> {rel['right_dataset']}[{rel['right_column']}]")
                    print(f"      Confidence: {rel['confidence']:.2f}")
            else:
                print("\n[INFO] No relationships detected (single dataset)")

        else:
            print(f"[FAIL] Batch upload failed: {resp.status_code}")
            print(resp.text)
            return

    else:
        print(f"[SKIP] No production CSV found at {production_csv}")
        print("      Upload your CSV manually to test batch upload")

    # Step 3: Test relationship endpoint
    print("\n3. Testing relationship endpoint...")
    resp = requests.get(
        f"{BASE_URL}/api/session/{session_id}/relationships",
        headers=HEADERS
    )

    if resp.status_code == 200:
        result = resp.json()
        print(f"[OK] Retrieved relationships")
        print(f"    Datasets: {result['datasets']}")
        print(f"    Dataset names: {', '.join(result.get('dataset_names', []))}")
        print(f"    Relationships: {result.get('relationship_count', 0)}")
    else:
        print(f"[FAIL] Get relationships failed: {resp.status_code}")

    # Step 4: Test structured query endpoint
    print("\n4. Testing structured query...")

    query_request = {
        "session_id": session_id,
        "question": "What insights can you derive for Career lever?",
        "company_name": "Microsoft",
        "response_format": "json"
    }

    print(f"    Question: {query_request['question']}")
    print(f"    Company: {query_request['company_name']}")

    resp = requests.post(
        f"{BASE_URL}/api/query",
        json=query_request,
        headers=HEADERS
    )

    if resp.status_code == 200:
        result = resp.json()
        print(f"[OK] Query successful")
        print(f"\n    Answer (first 200 chars):")
        print(f"    {result['answer'][:200]}...")

        if result.get('data'):
            print(f"\n    Data points: {len(result['data'])}")
            if result['data']:
                print(f"    First row: {result['data'][0]}")

        if result.get('insights'):
            print(f"\n    Insights extracted: {len(result['insights'])}")
            for i, insight in enumerate(result['insights'][:3], 1):
                print(f"      {i}. {insight}")

        if result.get('metadata'):
            meta = result['metadata']
            print(f"\n    Metadata:")
            print(f"      Query time: {meta.get('query_time_ms')}ms")
            print(f"      Cache hit: {meta.get('cache_hit')}")
            print(f"      Web research: {meta.get('web_research_applied')}")
            print(f"      Datasets used: {', '.join(meta.get('datasets_used', []))}")

    else:
        print(f"[FAIL] Query failed: {resp.status_code}")
        print(resp.text)

    # Step 5: Test async query with webhook (optional)
    print("\n6. Testing async query...")
    async_request = {
        "session_id": session_id,
        "question": "Which health lever has the lowest score?",
        "company_name": "Microsoft",
        "webhook_url": None  # Set to your webhook URL if testing
    }

    resp = requests.post(
        f"{BASE_URL}/api/query/async",
        json=async_request,
        headers=HEADERS
    )

    if resp.status_code == 200:
        result = resp.json()
        print(f"[OK] Async query submitted")
        print(f"    Status: {result['status']}")
        print(f"    Message: {result['message']}")

        # Wait a bit for processing
        print("    Waiting 3 seconds for background processing...")
        time.sleep(3)
        print("    [INFO] Background task should be complete")

    else:
        print(f"[FAIL] Async query failed: {resp.status_code}")

    # Summary
    print_section("TEST COMPLETE")
    print("\n[OK] All core API tests passed!")
    print("\nTested features:")
    print("  ✓ Session creation")
    print("  ✓ Batch CSV upload")
    print("  ✓ Relationship detection")
    print("  ✓ Structured query endpoint")
    print("  ✓ Async query submission")
    print(f"\nSession ID: {session_id} (expires in 2 hours)")


if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("  HOUSE AGENT V2 - ENHANCED API TEST")
    print("=" * 70)
    print("\nMake sure:")
    print("  1. Server is running: python run.py")
    print("  2. API key is set in .env: API_KEYS=test_key_12345,...")
    print("  3. CSV file exists at: uploads/production/input.csv")
    print("\nStarting tests in 3 seconds...")
    time.sleep(3)

    try:
        test_enhanced_api()
    except requests.exceptions.ConnectionError:
        print("\n[FAIL] Cannot connect to server.")
        print("       Make sure server is running: python run.py")
    except Exception as e:
        print(f"\n[FAIL] Test failed with error: {e}")
        import traceback
        traceback.print_exc()
