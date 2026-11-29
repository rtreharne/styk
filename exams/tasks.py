from celery import shared_task

from exams import build


@shared_task(ignore_result=True)
def write_exam(exam_id):
    """One request per task, so that a long exam never meets the task time limit."""
    if build.step(exam_id):
        write_exam.delay(exam_id)
