from celery import shared_task

from practice import jobs
from practice.numerical import jobs as numerical_jobs


@shared_task(ignore_result=True)
def write_questions(objective_id, student_id):
    jobs.run(objective_id, student_id)


@shared_task(ignore_result=True)
def write_templates(run_id):
    if numerical_jobs.step(run_id):
        write_templates.delay(run_id)
