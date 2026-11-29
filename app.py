"""Retired Streamlit entry point."""

def main():
    print("The legacy Streamlit interface has been retired.")
    print("Use the authenticated ResearchMind FastAPI application.")
    print("Start with:")
    print("python -m uvicorn researchmind.api.main:app --host 127.0.0.1 --port 8000")
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
