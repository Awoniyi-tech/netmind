import subprocess
import sys
from pathlib import Path


def check_env():
    env_file = Path(".env")
    if not env_file.exists():
        print("No .env file found. Copy .env.example to .env and add your API key.")
        sys.exit(1)

    from dotenv import load_dotenv
    import os
    load_dotenv()

    if not os.getenv("GOOGLE_API_KEY") or \
       os.getenv("GOOGLE_API_KEY") == "your_google_ai_studio_key_here":
        print("Set your GOOGLE_API_KEY in .env before running.")
        sys.exit(1)


def check_docs():
    markdown_dir = Path("docs/markdown")
    md_files = list(markdown_dir.rglob("*.md"))
    if not md_files:
        print("No markdown files found in docs/markdown/")
        print("Add your documents and restart.")
        sys.exit(1)
    print(f"Found {len(md_files)} markdown file(s).")


def run_ui():
    check_env()
    check_docs()
    print("Starting NetMind UI...")
    subprocess.run([
        sys.executable, "-m", "streamlit", "run",
        "frontend/app.py",
        "--server.port", "8501",
        "--server.headless", "false",
        "--theme.base", "dark",
    ])


def run_api():
    check_env()
    check_docs()
    print("Starting NetMind API on http://localhost:8000")
    print("Docs available at http://localhost:8000/docs")
    subprocess.run([
        sys.executable, "-m", "uvicorn",
        "api:app",
        "--host", "0.0.0.0",
        "--port", "8000",
        "--reload",
    ])


def run_both():
    check_env()
    check_docs()
    import threading
    api_thread = threading.Thread(target=run_api, daemon=True)
    api_thread.start()
    run_ui()


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] == "ui":
        run_ui()
    elif args[0] == "api":
        run_api()
    elif args[0] == "both":
        run_both()
    else:
        print("Usage: python main.py [ui|api|both]")
        print("  ui   — Streamlit frontend only (default)")
        print("  api  — FastAPI backend only")
        print("  both — Run both simultaneously")
