from django.conf import settings
from django.urls import include, path

from . import views, sync, extra, assets

def module_routes(modules):
    return [path(prefix + "/", include((package + ".urls", prefix)))
            for package, prefix, _ in modules]


urlpatterns = []
if any(name == "delivery" for name, _, _ in settings.MODULES):
    from . import voice
    urlpatterns += [
        path("voice/", voice.page),
        path("voice/command/", voice.command),
        path("voice/assets/<str:version>/<str:name>", voice.asset),
    ]

urlpatterns += [
    path("manifest.webmanifest", assets.manifest),
    path("settings/PDC-shortcut.mobileconfig", assets.iphone_shortcut),
    path("apple-touch-icon-180x180.png", assets.icon, {"size": 180}),
    path("apple-touch-icon-180x180-precomposed.png", assets.icon, {"size": 180}),
    path("apple-touch-icon.png", assets.icon, {"size": 180}),
    path("apple-touch-icon-precomposed.png", assets.icon, {"size": 180}),
    path("favicon.ico", assets.icon, {"size": 32}),
    path("favicon-32.png", assets.icon, {"size": 32}),
    path("icon-192.png", assets.icon, {"size": 192}),
    *[path(url[1:], assets.asset, {"kind": kind}) for kind, url in assets.urls.items()],
    path("system/", extra.system, name="system"),
    path("organizer.json", extra.export),
    path("capture/", sync.asset, {"name": "capture"}),
    path("pdc.js", sync.asset, {"name": "pdc.js"}),
    path("sw.js", sync.asset, {"name": "sw.js"}),
    path("sync/", sync.sync),
    path("login/", views.signin, name="login"),
    path("logout/", views.signout, name="logout"),
    path("", views.workspace, name="home"),
    path("settings/", views.preferences, name="settings"),
    path("data/", views.data, name="data"),
    path("data/export/<str:kind>/", views.export, name="export"),
    path("data/backup/", views.backup, name="backup"),
    *module_routes(settings.MODULES),
]

