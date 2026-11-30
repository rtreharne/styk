from celery import shared_task

from practice import jobs
from practice.numerical import jobs as numerical_jobs
from practice.numerical import jobs_student


@shared_task(ignore_result=True)
def write_questions(objective_id, student_id):
    jobs.run(objective_id, student_id)


@shared_task(ignore_result=True)
def write_numerical(objective_id, student_id):
    jobs_student.run(objective_id, student_id)


@shared_task(ignore_result=True)
def write_templates(run_id):
    if numerical_jobs.step(run_id):
        write_templates.delay(run_id)


@shared_task(ignore_result=True)
def fill_stock(block_id):
    # Imported here: the module queues this task, so each needs the other.
    from practice import stock

    if stock.step(block_id):
        fill_stock.delay(block_id)
