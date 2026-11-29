from django.urls import path

from exams import views

BASE = "courses/<int:pk>/exams/"
ONE = BASE + "<int:exam_pk>/"
QUESTION = ONE + "questions/<int:question_pk>/"

urlpatterns = [
    path(BASE, views.exam_list, name="exams"),
    path(ONE, views.exam_page, name="exam"),
    path(ONE + "status/", views.status, name="exam_status"),
    path(ONE + "write/", views.write_rest, name="exam_write"),
    path(ONE + "final/", views.finalise, name="exam_finalise"),
    path(ONE + "reopen/", views.reopen, name="exam_reopen"),
    path(ONE + "delete/", views.delete, name="exam_delete"),
    path(QUESTION, views.edit_question, name="exam_question_edit"),
    path(QUESTION + "remove/", views.remove_question, name="exam_question_remove"),
    path(ONE + "paper.pdf", views.download, {"what": "paper"}, name="exam_paper"),
    path(ONE + "answer-sheet.pdf", views.download, {"what": "sheet"}, name="exam_sheet"),
    path(ONE + "answer-key.pdf", views.download, {"what": "key"}, name="exam_key"),
]
