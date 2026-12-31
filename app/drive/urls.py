from django.urls import path
from . import views, shortcut

urlpatterns = [
    path("", views.home, name="home"),
    path("shortcut/", shortcut.setup, name="shortcut"),
    path("check-key/", shortcut.check_key),
    path("drop/", shortcut.drop),
    path("upload/", views.upload, name="upload"),
    path("folder/", views.folder, name="folder"),
    path("folder/<int:pk>/", views.folder, name="rename"),
    path("<int:pk>/", views.edit, name="edit"),
    path("<int:pk>/preview/", views.preview, name="preview"),
    path("<int:pk>/download/", views.download, name="download"),
    path("<int:pk>/star/", views.star, name="star"),
    path("inbox/<int:pk>/", views.import_memo, name="import"),
]
