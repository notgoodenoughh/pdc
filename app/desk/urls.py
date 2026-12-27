from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("new/", views.memo, name="memo"),
    path("memo/<int:pk>/", views.memo, name="edit"),
    path("file/<int:pk>/", views.download, name="file"),
    path("process/<int:pk>/", views.process, name="process"),
    path("task/", views.task, name="task"),
    path("task/<int:pk>/", views.task, name="edit_task"),
    path("complete/<int:pk>/", views.complete, name="complete"),
]
