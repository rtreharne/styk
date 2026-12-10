from django.urls import path

from courses import views, views_content, views_creator, views_frame, views_import, views_preview

urlpatterns = [
    path("courses/", views.dashboard, name="dashboard"),
    path("courses/new/", views_creator.new_course, name="course_new"),
    path("courses/<int:pk>/", views.course_detail, name="course"),
    path("courses/<int:pk>/edit/", views_creator.edit_course, name="course_edit"),
    path("courses/<int:pk>/delete/", views_creator.delete_course, name="course_delete"),
    path("courses/<int:pk>/publish/", views_creator.publish, name="course_publish"),
    path("courses/<int:pk>/unpublish/", views_creator.unpublish, name="course_unpublish"),
    path("courses/<int:pk>/link/", views_creator.replace_link, name="course_replace_link"),
    path("courses/<int:pk>/leave/", views.leave, name="course_leave"),
    path("courses/<int:pk>/preview/", views_preview.page, name="course_preview"),
    path("courses/<int:pk>/preview/start/", views_preview.start, name="preview_start"),
    path("courses/<int:pk>/preview/start/<int:block_pk>/", views_preview.start, name="preview_block_start"),
    path("courses/<int:pk>/preview/reset/", views_preview.reset, name="preview_reset"),
    path("courses/<int:pk>/blocks/", views_creator.create_block, name="block_new"),
    path("courses/<int:pk>/import/", views_import.import_captions, name="import_captions"),
    path("courses/<int:pk>/blocks/<int:block_pk>/", views_content.block_page, name="block"),
    path("courses/<int:pk>/blocks/<int:block_pk>/rename/", views_creator.edit_block, name="block_edit"),
    path("courses/<int:pk>/blocks/<int:block_pk>/upload/", views_content.upload, name="block_upload"),
    path("courses/<int:pk>/blocks/<int:block_pk>/status/", views_content.status, name="block_status"),
    path("courses/<int:pk>/blocks/<int:block_pk>/written/", views_content.written, name="block_written"),
    path("courses/<int:pk>/blocks/<int:block_pk>/publish/", views_content.publish, name="block_publish"),
    path("courses/<int:pk>/blocks/<int:block_pk>/unpublish/", views_content.unpublish, name="block_unpublish"),
    path(
        "courses/<int:pk>/blocks/<int:block_pk>/objectives/new/",
        views_content.edit_objective,
        name="objective_new",
    ),
    path(
        "courses/<int:pk>/blocks/<int:block_pk>/objectives/<int:objective_pk>/",
        views_content.edit_objective,
        name="objective_edit",
    ),
    path(
        "courses/<int:pk>/blocks/<int:block_pk>/objectives/<int:objective_pk>/needs/",
        views_content.objective_needs,
        name="objective_needs",
    ),
    path(
        "courses/<int:pk>/blocks/<int:block_pk>/objectives/<int:objective_pk>/move/",
        views_content.reorder_objective,
        name="objective_move",
    ),
    path(
        "courses/<int:pk>/blocks/<int:block_pk>/objectives/<int:objective_pk>/delete/",
        views_content.delete_objective,
        name="objective_delete",
    ),
    path(
        "courses/<int:pk>/blocks/<int:block_pk>/delete/",
        views_creator.delete_block,
        name="block_delete",
    ),
    path(
        "courses/<int:pk>/blocks/<int:block_pk>/move/",
        views_creator.reorder_block,
        name="block_move",
    ),
    path("embed/<slug:token>/", views_frame.card, name="embed_card"),
    path("embed/<slug:token>/connect/", views_frame.connect, name="embed_connect"),
    path("embed/<slug:token>/session/", views_frame.session, name="embed_session"),
    path("join/<slug:token>/", views.join, name="join"),
    path("join/<slug:token>/blocks/<int:block_pk>/", views.join_block, name="join_block"),
]
