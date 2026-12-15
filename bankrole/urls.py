from django.urls import path
from training import views

urlpatterns = [
    path("", views.index),
    path("glossary/", views.index),
    path("api/state", views.state),
    path("api/glossary", views.glossary),
    path("api/shifts", views.start),
    path("api/shifts/<uuid:pk>/discard", views.discard),
    path("api/shifts/<uuid:pk>/<str:op>", views.action),
]
from django.contrib import admin

urlpatterns += [
    path("admin/", admin.site.urls),
    path("api/account", views.account),
    path("api/read/<uuid:pk>/<str:op>", views.read),
]
