from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("profile/", views.profile, name="profile"),
    path("new/", views.entry, name="new"),
    path("<int:pk>/", views.entry, name="edit"),
]
