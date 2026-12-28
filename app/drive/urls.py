from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("upload/", views.upload, name="upload"),
    path("folder/", views.folder, name="folder"),
    path("folder/<int:pk>/", views.folder, name="rename"),
    path("<int:pk>/", views.edit, name="edit"),
    path("<int:pk>/download/", views.download, name="download"),
    path("<int:pk>/star/", views.star, name="star"),
    path("inbox/<int:pk>/", views.import_memo, name="import"),
]
