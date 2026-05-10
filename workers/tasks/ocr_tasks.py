"""
workers/tasks/ocr_tasks.py
Celery task: download image from S3 → run OCR pipeline → store result in Redis.
"""
from __future__ import annotations

import asyncio
import json
import logging

from workers.celery_app import celery_app

logger = logging.getLogger(__name__)

RESULT_TTL = 3600  # 1 hour


@celery_app.task(
    bind=True,
    name="ocr_tasks.process_medicine_scan",
    max_retries=3,
    default_retry_delay=10,
    queue="ocr",
)
def process_medicine_scan(self, task_id: str, s3_key: str, user_id: str) -> dict:
    """
    Download image from S3, run OCR pipeline, store result in Redis.
    Updates MedicineScan document status throughout.
    """
    return asyncio.get_event_loop().run_until_complete(
        _async_process_scan(self, task_id, s3_key, user_id)
    )


async def _async_process_scan(task, task_id: str, s3_key: str, user_id: str) -> dict:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError

    from core.config import settings
    from core.redis import get_redis_pool
    from models.medicine import MedicineScan
    from services.ocr_service import process_scan

    # Initialise DB and Redis for this worker process
    from core.database import connect_db
    from core.redis import init_redis

    try:
        await init_redis()
    except Exception:
        pass
    try:
        await connect_db()
    except Exception:
        pass

    redis = get_redis_pool()
    result_key = f"scan_result:{task_id}"

    # Update scan status to processing
    scan = await MedicineScan.find_one(MedicineScan.task_id == task_id)
    if scan:
        scan.status = "processing"
        await scan.save()

    try:
        # Download from S3
        s3 = boto3.client(
            "s3",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
        response = s3.get_object(Bucket=settings.S3_BUCKET_NAME, Key=s3_key)
        image_bytes = response["Body"].read()

        # Run OCR pipeline
        result = await process_scan(image_bytes=image_bytes, user_id=user_id)

        # Build final result
        final_result = {
            "task_id": task_id,
            "status": "completed",
            **result,
        }

        # Store in Redis with TTL
        await redis.setex(result_key, RESULT_TTL, json.dumps(final_result))

        # Update MedicineScan document
        if scan:
            scan.status = "completed"
            scan.medicine_name = result.get("medicine_name")
            scan.verified = result.get("verified", False)
            scan.confidence = result.get("confidence")
            scan.expiry_date = result.get("expiry_date")
            scan.warnings = result.get("warnings", [])
            scan.openfda_data = result.get("openfda_data", {})
            await scan.save()

        logger.info("OCR scan completed for task_id=%s", task_id)
        return final_result

    except (BotoCoreError, ClientError) as exc:
        logger.error("S3 download failed for task_id=%s: %s", task_id, exc)
        error_result = {"task_id": task_id, "status": "failed", "error_message": str(exc)}
        await redis.setex(result_key, RESULT_TTL, json.dumps(error_result))
        if scan:
            scan.status = "failed"
            scan.error_message = str(exc)
            await scan.save()
        raise task.retry(exc=exc, countdown=30)

    except Exception as exc:
        logger.error("OCR processing failed for task_id=%s: %s", task_id, exc)
        error_result = {"task_id": task_id, "status": "failed", "error_message": str(exc)}
        await redis.setex(result_key, RESULT_TTL, json.dumps(error_result))
        if scan:
            scan.status = "failed"
            scan.error_message = str(exc)
            await scan.save()
        raise task.retry(exc=exc, countdown=60)
