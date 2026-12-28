from django.urls import path
from . import views, goal_views

app_name = "delivery"
urlpatterns = [
    path("", views.home, name="home"),
    path("goals/", goal_views.goals, name="goals"),
    path("goals/edit/<int:pk>/", goal_views.edit, name="edit_goal"),
    path("goals/new/<str:kind>/", goal_views.edit, name="goal"),
    path("preview/", views.preview, name="preview"),
    path("new/", views.shift, name="new"),
    path("shift/<int:pk>/", views.detail, name="detail"),
    path("shift/<int:pk>/edit/", views.shift, name="edit"),
    path("parameters/", views.defaults, name="defaults"),
    path("payment/", views.payment, name="payment"),
    path("payment/<int:pk>/", views.payment, name="edit_payment"),
    path("archive/<str:kind>/<int:pk>/", views.archive, name="archive"),
    path("plans/", views.plans, name="plans"),
    path("plans/new/", views.plan, name="plan"),
    path("plans/<int:pk>/", views.plan, name="edit_plan"),
    path("export/<str:kind>/", views.export, name="export"),
]
