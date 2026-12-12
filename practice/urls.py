from django.urls import path

from practice import views_creator, views_numerical, views_record, views_sprint, views_student

BLOCK = "courses/<int:pk>/blocks/<int:block_pk>/"

urlpatterns = [
    path(BLOCK + "practise/", views_student.overview, name="practise"),
    path(BLOCK + "practise/next/", views_student.next_question, name="practise_next"),
    path("courses/<int:pk>/groups/<int:week>/practise/", views_student.next_in_group, name="practise_group"),
    path(BLOCK + "practise/status/", views_student.status, name="practise_status"),
    path(BLOCK + "sprint/", views_sprint.start, name="sprint_start"),
    path("sprint/<int:run_pk>/", views_sprint.run_page, name="sprint"),
    path("sprint/<int:run_pk>/answer/", views_sprint.answer, name="sprint_answer"),
    path("practise/<int:serving_pk>/", views_student.question, name="question"),
    path("practise/<int:serving_pk>/check/", views_student.check, name="question_check"),
    path("practise/<int:serving_pk>/set-aside/", views_student.set_aside, name="question_set_aside"),
    path("practise/<int:serving_pk>/left/", views_student.leave, name="question_left"),
    path("practise/<int:serving_pk>/report/", views_student.report, name="question_report"),
    path(BLOCK + "questions/", views_creator.question_list, name="questions"),
    path(BLOCK + "questions/<int:question_pk>/", views_creator.edit_question, name="question_edit"),
    path(BLOCK + "questions/<int:question_pk>/retire/", views_creator.retire_question, name="question_retire"),
    path(BLOCK + "questions/<int:question_pk>/dismiss/", views_creator.dismiss_reports, name="question_dismiss"),
    path(BLOCK + "numerical/", views_numerical.templates, name="numerical"),
    path(BLOCK + "numerical/write/", views_numerical.write, name="numerical_write"),
    path(BLOCK + "numerical/status/", views_numerical.status, name="numerical_status"),
    path(BLOCK + "numerical/<int:template_pk>/retire/", views_numerical.retire, name="numerical_retire"),
    path("courses/<int:pk>/progress/", views_creator.progress, name="progress"),
    path("courses/<int:pk>/engagement/", views_creator.engagement_record, name="engagement"),
    path("courses/<int:pk>/record/", views_record.course_records, name="course_records"),
    path("records/<int:record_pk>/pdf/", views_record.record_download, name="record_download"),
    path("records/<int:record_pk>/delete/", views_record.record_delete, name="record_delete"),
    # Short, because people may type it from the page.
    path("r/<slug:token>/", views_record.record_public, name="record_public"),
]
