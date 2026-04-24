# 🪟 Windows Setup Guide

Complete step-by-step guide to running Smart Document Analyzer on Windows.

---

## Quick start (3 steps)

```
1. Install Python  →  https://python.org/downloads  (tick "Add to PATH")
2. Double-click    →  scripts\run.bat
3. Open browser   →  http://localhost:8501
```

That's it. The script handles everything else automatically.

---

## Prerequisites

### Required

| Tool | Download | Notes |
|---|---|---|
| **Python 3.10+** | https://python.org/downloads | ✅ Tick **"Add Python to PATH"** during install |

### Optional (improve PDF handling)

| Tool | Download | Why |
|---|---|---|
| Tesseract OCR | https://github.com/UB-Mannheim/tesseract/wiki | Scanned PDF support |
| Ghostscript | https://www.ghostscript.com/releases/gsdnld.html | Some PDF operations |
| Poppler | https://github.com/oschwartz10612/poppler-windows/releases | pdfinfo / pdfplumber |

> After installing Poppler, add its `bin\` folder to your system PATH.

---

## Running the script

### Option A — Double-click (easiest)
Just double-click `scripts\run.bat`. A terminal window opens and the app launches.

### Option B — Command Prompt
```cmd
cd C:\path\to\smart-doc-analyzer
scripts\run.bat
```

### Option C — PowerShell directly
```powershell
cd C:\path\to\smart-doc-analyzer
powershell -ExecutionPolicy Bypass -File scripts\run.ps1
```

---

## Available flags

| Flag | What it does |
|---|---|
| *(none)* | Normal launch — setup + open app |
| `--check` | Check all dependencies without launching |
| `--reset` | Wipe all data and restart fresh |
| `--docker` | Launch via Docker Compose |
| `--port=8502` | Use a custom port (default: 8501) |

**Examples:**
```cmd
scripts\run.bat --check
scripts\run.bat --port=8502
scripts\run.bat --reset
scripts\run.bat --docker
```

---

## First-run checklist

After the first launch the script creates a `.env` file. You **must** add an API key before the chat feature works:

1. Open `.env` in Notepad (or any editor)
2. Find the line: `GROQ_API_KEY=your_groq_api_key_here`
3. Replace `your_groq_api_key_here` with your real key
4. Save the file and re-run the script

**Get a free Groq API key** (takes 30 seconds):
👉 https://console.groq.com

---

## Troubleshooting

### "execution of scripts is disabled"
PowerShell's default policy blocks scripts. Fix it once:
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```
Then re-run `run.bat`.

### "'python' is not recognized"
Python isn't in your PATH. Two options:
- Re-run the Python installer and tick **"Add Python to PATH"**
- Or use the Python Launcher: `py --version` should work if the launcher is installed

### "pip install" fails with permission errors
Run Command Prompt as Administrator, or add `--user` to the pip command inside `run.ps1`.

### Port 8501 already in use
Use a different port:
```cmd
scripts\run.bat --port=8502
```

### Virtual environment issues
Delete `.venv` and re-run — the script will recreate it:
```cmd
rmdir /s /q .venv
scripts\run.bat
```

### App opens but chat gives errors
Check your `.env` file — the `GROQ_API_KEY` (or `OPENAI_API_KEY`) must be set to a real key, not the placeholder text.

---

## Docker on Windows

If you prefer Docker:

1. Install **Docker Desktop** from https://www.docker.com/products/docker-desktop
2. Make sure it's running (check the system tray icon)
3. Run:
   ```cmd
   scripts\run.bat --docker
   ```

---

## Uninstall / clean up

```cmd
:: Remove virtual environment and cached data
rmdir /s /q .venv
rmdir /s /q data\uploads
rmdir /s /q data\processed
rmdir /s /q data\vectorstore
rmdir /s /q logs
del .env
```
