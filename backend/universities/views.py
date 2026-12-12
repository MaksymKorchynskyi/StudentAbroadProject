from urllib.parse import urlencode

from django.db.models import Q
from django.http import HttpResponsePermanentRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import translation
from django_countries import countries as all_countries
from rest_framework import generics
from rest_framework.permissions import AllowAny

from programs.models import Program

from .models import University
from .serializers import UniversityOptionsSerializer, UniversitySerializer


class UniversityListView(generics.ListAPIView):
    serializer_class = UniversitySerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = University.objects.filter(is_approved=True)
        country = self.request.query_params.get("country", "").strip().upper()[:2]
        if country:
            queryset = queryset.filter(country=country)
        search = self.request.query_params.get("search", "").strip()[:100]
        if search:
            queryset = queryset.filter(
                Q(name_uk__icontains=search) | Q(name_en__icontains=search)
                | Q(description_uk__icontains=search) | Q(description_en__icontains=search)
                | Q(location_uk__icontains=search) | Q(location_en__icontains=search)
            )
        return queryset.order_by("name_uk")


class UniversityDetailView(generics.RetrieveAPIView):
    queryset = University.objects.filter(is_approved=True)
    serializer_class = UniversitySerializer
    permission_classes = [AllowAny]


class UniversityOptionsView(generics.ListAPIView):
    serializer_class = UniversityOptionsSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return University.objects.filter(is_approved=True).order_by("name_uk")


def university_page_view(request, slug=None):
    """Slug URL renders the page; legacy ?id= URLs get a 301 to the slug URL."""
    if not slug:
        uni_id = request.GET.get("id", "").strip()
        if not uni_id.isdigit():
            return HttpResponsePermanentRedirect(reverse("uni-list"))
        university = get_object_or_404(University, pk=int(uni_id), is_approved=True)
        redirect_url = university.get_absolute_url()
        query_params = request.GET.copy()
        query_params.pop("id", None)
        if query_params:
            redirect_url = f"{redirect_url}?{urlencode(query_params, doseq=True)}"
        return HttpResponsePermanentRedirect(redirect_url)

    university = get_object_or_404(University, slug=slug, is_approved=True)
    programs = (
        Program.objects.filter(Q(university=university) | Q(home_university=university), is_approved=True)
        .select_related("university", "home_university")
        .distinct()
        .order_by("-created_at")
    )
    uni_name = university.name_en or university.name_uk or "University"
    description = (university.description_en or university.description_uk or "").strip()[:160]
    if not description:
        description = (
            f"Explore exchange programs at {uni_name}. "
            "Find details about study opportunities and student experiences."
        )
    return render(request, "uni-read-more.html", {
        "university": university,
        "programs": programs,
        "meta_title": f"{uni_name} | StudentAbroad",
        "meta_description": description,
        "og_type": "article",
        "breadcrumbs": [
            {"name": "Home", "url": reverse("index")},
            {"name": "Universities", "url": reverse("uni-list")},
            {"name": uni_name, "url": university.get_absolute_url()},
        ],
    })


def university_list_page(request):
    universities = University.objects.filter(is_approved=True).order_by("name_uk")
    used_country_codes = {code for code in universities.values_list("country", flat=True) if code}

    with translation.override("en"):
        en_names = dict(all_countries)
    with translation.override("uk"):
        uk_names = dict(all_countries)

    countries_data = sorted(
        (
            {"code": code, "name_en": en_names.get(code, code), "name_uk": uk_names.get(code, code)}
            for code in used_country_codes
        ),
        key=lambda item: item["name_uk"],
    )
    return render(request, "uni-list.html", {
        "universities": universities,
        "countries": countries_data,
        "meta_title": "Universities | StudentAbroad",
        "meta_description": (
            "Browse partner universities offering exchange programs. "
            "Find the right institution for your study abroad experience."
        ),
    })
