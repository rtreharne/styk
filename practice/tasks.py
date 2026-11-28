from celery import shared_task

from practice import jobs


@shared_task(ignore_result=True)
def write_questions(objective_id, student_id):
    jobs.run(objective_id, student_id)
