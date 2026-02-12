"""
Quick launcher for APP 2 CLI

Usage:
    python run_cli.py
"""
import asyncio
from cli import main

if __name__ == "__main__":
    print("\n>> Starting APP 2 CLI...\n")
    asyncio.run(main())
