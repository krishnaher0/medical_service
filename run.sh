#!/bin/bash
# run.sh — Start the MedicalApp backend locally (no Docker)
# Usage: bash run.sh

set -e

echo ""
echo "=========================================="
echo "  MedicalApp Backend — Local Startup"
echo "=========================================="
echo ""

# ── Check MongoDB ──────────────────────────────────────────────────────────────
echo "1. Checking MongoDB..."
if mongosh --eval "db.adminCommand('ping')" --quiet > /dev/null 2>&1; then
    echo "   ✅ MongoDB is running"
else
    echo "   ❌ MongoDB not running. Starting it..."
    brew services start mongodb-community
    sleep 3
fi

# ── Check Redis ────────────────────────────────────────────────────────────────
echo "2. Checking Redis..."
if redis-cli ping > /dev/null 2>&1; then
    echo "   ✅ Redis is running"
else
    echo "   ❌ Redis not running. Starting it..."
    brew services start redis
    sleep 2
fi

# ── Activate virtual environment ───────────────────────────────────────────────
echo "3. Activating virtual environment..."
if [ ! -d "venv" ]; then
    echo "   Creating venv..."
    python3 -m venv venv
fi
source venv/bin/activate
echo "   ✅ venv active"

# ── Install/verify dependencies ────────────────────────────────────────────────
echo "4. Checking dependencies..."
if ! python -c "import fastapi" > /dev/null 2>&1; then
    echo "   Installing dependencies (first time, takes 3-5 min)..."
    pip install --upgrade pip --quiet
    pip install -r requirements.txt --quiet
fi
echo "   ✅ Dependencies ready"

# ── Start FastAPI ──────────────────────────────────────────────────────────────
echo ""
echo "=========================================="
echo "  Starting FastAPI on http://localhost:8000"
echo "  Swagger UI: http://localhost:8000/docs"
echo "  Press Ctrl+C to stop"
echo "=========================================="
echo ""

uvicorn main:app --host 0.0.0.0 --port 8000 --reload --log-level info
