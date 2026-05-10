#!/bin/bash
# run_worker.sh — Start Celery worker locally
# Run in a SEPARATE terminal tab after run.sh

set -e

source venv/bin/activate

echo "Starting Celery worker..."
celery -A workers.celery_app.celery_app worker \
    --loglevel=info \
    --concurrency=2 \
    --queues=default,ocr,notifications,rewards
