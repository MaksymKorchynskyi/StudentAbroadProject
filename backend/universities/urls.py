from django.urls import path

from .views import UniversityDetailView, UniversityListView, UniversityOptionsView

# Публічний API тільки для читання (лише опубліковані університети).
urlpatterns = [
    path("", UniversityListView.as_view(), name="api-university-list"),
    path("<int:pk>/", UniversityDetailView.as_view(), name="api-university-detail"),
    path("options/", UniversityOptionsView.as_view(), name="university-options"),
]
