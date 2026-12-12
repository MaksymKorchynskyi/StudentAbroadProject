from django.urls import path

from . import views

app_name = "faq"

# GET /faq/api/faq/?lang=en|ua — опубліковані питання (JSON)
urlpatterns = [
    path("api/faq/", views.faq_list, name="faq_list"),
]
