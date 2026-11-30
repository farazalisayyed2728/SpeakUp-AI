from celery import shared_task

from .services import process_analysis_job


@shared_task(name="analysis.process_job", queue="heavy")
def process_analysis_job_task(job_id: int) -> str:
    job = process_analysis_job(job_id)
    return job.status if job is not None else "completed"
