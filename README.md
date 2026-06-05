Plum Intern Assignment — Rishab

Overview
- This repository contains the Plum intern assignment: scripts to convert, adjudicate, and test document processing.

Prerequisites
- Python 3.8+ (Windows)
- Git (optional)

Quick setup

PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

Usage
- Run the main app server (if needed):

```powershell
python app\main.py
```

- Run the test suite / test runner:

```powershell
python run_tests.py
# or
python api_test_runner.py
```

Project structure (high level)
- `app/` — application entry and static assets
- `processed/` — sample processed JSON documents
- `uploads/` — upload fixtures
- `*.py` — scripts for conversion, adjudication and testing (e.g., `converter.py`, `adjudicator.py`)
- `requirements.txt` — Python dependencies

Notes
- See `sample_documents_guide.md` and `plum_intern_assignment.md` for more details about expected inputs and evaluation.

Contact
- Maintainer: Rishab (local workspace)
