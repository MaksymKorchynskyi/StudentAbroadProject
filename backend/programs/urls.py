from django.urls import path

from . import views

# Публічний API тільки для читання. Нові програми приймаються лише через
# захищену форму /share-my-program.html (Turnstile, ліміти, валідація).
urlpatterns = [
    path("", views.ProgramList.as_view(), name="api-program-list"),
    path("<int:pk>/", views.ProgramDetail.as_view(), name="api-program-detail"),
    path("university/<int:university_id>/", views.UniversityPrograms.as_view(), name="university-programs"),
    path("home-university/", views.HomeUniversityPrograms.as_view(), name="home-university-programs"),
    path("options/", views.ProgramOptions.as_view(), name="program-options"),
]
