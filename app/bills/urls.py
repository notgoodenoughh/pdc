from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("trend/", views.trend, name="trend"),
    path("new/<str:kind>/", views.edit, name="new"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/edit/", views.edit, name="edit"),
    path("<int:pk>/pay/", views.pay, name="pay"),
    path("<int:pk>/undo/", views.undo, name="undo"),
    path("<int:pk>/compare/<int:payment_id>/", views.compare, name="compare"),
    path("<int:pk>/receipt/<int:payment_id>/", views.receipt, name="receipt"),
    path("export/", views.export, name="export"),
]
