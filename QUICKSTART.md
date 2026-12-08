# Quick Start Guide

## 5-Minute Setup

### Prerequisites
- Python 3.12 with the `venv` module (see `.python-version`)
- Node.js 22 with npm (see `.nvmrc`)

### Install All Dependencies (Linux/macOS or Factory Environment)

From the repository root:

```bash
bash scripts/setup.sh
```

In a Factory Environment, use this command as the repository setup script,
not the global setup script. The global script runs from the home directory.
The base environment must already provide Python 3.12 with `venv` and Node.js 22.
Setup installs runtime and test dependencies without starting services or
seeding data, and can be rerun. No activated virtual environment is needed.
To choose an interpreter explicitly:

```bash
PYTHON=/path/to/python3.12 bash scripts/setup.sh
```

If an existing `backend/venv` uses another Python version or is incomplete,
setup stops with a clear error rather than deleting it. Move it aside or choose
the matching interpreter, then rerun. Do not commit generated virtual environments.

The manual equivalent is below.

### Backend Setup

```bash
cd backend
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pip check
```

### Start Backend

```bash
uvicorn app.main:app --reload
```

### Seed Database (New Terminal)

```bash
cd backend
source venv/bin/activate  # Windows: venv\Scripts\activate
python -m app.utils.seed_data
```

**Note:** Backend must be running before seeding!

Backend will run at **http://localhost:8000**

### Frontend Setup (New Terminal)

```bash
cd frontend
npm ci --include=dev
npm run dev
```

Frontend will run at **http://localhost:5173**

### Open the App

Navigate to **http://localhost:5173** in your browser.

You should see:
- ✅ Dashboard with stats
- ✅ 10-15 transactions in "Held" queue
- ✅ Alert banner at top

## Next Steps

1. **Review a transaction** - Click "Review Transaction" on any held item
2. **Make a decision** - Approve, Reject, or Escalate
3. **Check the demo guide** - See `docs/demo.md` for 6 Factory Droid scenarios

## Common Issues

**Port already in use?**
```bash
# Find and kill process
lsof -i :8000
kill -9 <PID>
```

**Database not seeded?**
```bash
cd backend
python -m app.utils.seed_data
```

**Frontend won't start?**
```bash
cd frontend
npm ci --include=dev
```

Keep `package-lock.json`; it records the dependency versions used by setup.

## Documentation

- 📖 [Full Demo Guide](docs/demo.md) - 6 Factory Droid testing scenarios
- 🏗️ [Architecture](docs/architecture.md) - Technical details
- 📚 [API Documentation](docs/api.md) - REST API endpoints
- 📝 [README](README.md) - Complete project overview
