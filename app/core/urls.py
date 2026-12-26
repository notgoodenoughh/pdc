from django.conf import settings
from django.urls import include, path

from . import views

def module_routes(modules):
    return [path(prefix + "/", include((package + ".urls", prefix)))
            for package, prefix, _ in modules]


urlpatterns = [
    path("login/", views.signin, name="login"),
    path("logout/", views.signout, name="logout"),
    path("", views.workspace, name="home"),
    path("settings/", views.preferences, name="settings"),
    path("data/", views.data, name="data"),
    path("data/export/<str:kind>/", views.export, name="export"),
    path("data/backup/", views.backup, name="backup"),
    *module_routes(settings.MODULES),
]

