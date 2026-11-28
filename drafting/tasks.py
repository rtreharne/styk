from celery import shared_task

from drafting import jobs


@shared_task(ignore_result=True)
def draft(job_id):
    """The queue carries the job number and nothing else."""
    jobs.run(job_id)
