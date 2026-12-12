import json
import logging
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponsePermanentRedirect, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import translation
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django_countries import countries as all_countries
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from config.http import get_client_ip
from universities.models import University

from . import protection
from .models import Program
from .serializers import ProgramSerializer

logger = logging.getLogger(__name__)

_PROGRAM_RELATED = ("university", "home_university")


# ============================================================
# ПУБЛІЧНИЙ API (тільки читання, лише опубліковані програми)
# ============================================================
class ProgramList(generics.ListAPIView):
    serializer_class = ProgramSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Program.objects.filter(is_approved=True).select_related(*_PROGRAM_RELATED)
        search = self.request.query_params.get("search", "").strip()[:100]
        if search:
            queryset = queryset.filter(
                Q(name_uk__icontains=search) | Q(name_en__icontains=search)
                | Q(description_uk__icontains=search) | Q(description_en__icontains=search)
                | Q(faculty_uk__icontains=search) | Q(faculty_en__icontains=search)
            )
        return queryset


class ProgramDetail(generics.RetrieveAPIView):
    queryset = Program.objects.filter(is_approved=True).select_related(*_PROGRAM_RELATED)
    serializer_class = ProgramSerializer
    permission_classes = [AllowAny]


class UniversityPrograms(generics.ListAPIView):
    serializer_class = ProgramSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return Program.objects.filter(
            university_id=self.kwargs["university_id"], is_approved=True
        ).select_related(*_PROGRAM_RELATED)


class HomeUniversityPrograms(generics.ListAPIView):
    serializer_class = ProgramSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        home_university = self.request.query_params.get("home_university", "").strip()[:200]
        queryset = Program.objects.filter(is_approved=True).select_related(*_PROGRAM_RELATED)
        if home_university:
            queryset = queryset.filter(
                Q(home_university__name_uk__icontains=home_university)
                | Q(home_university__name_en__icontains=home_university)
            )
        return queryset


class ProgramOptions(APIView):
    """Public list of choices. The labels are fixed here, in English, as the API has
    always returned them; the model's choices carry the Ukrainian admin labels."""
    permission_classes = [AllowAny]

    STUDY_LEVELS = {"Bachelor": "Bachelor", "Master": "Master", "PhD": "PhD", "Other": "Other"}
    PROGRAM_TYPES = {"exchange": "Exchange Program", "degree": "Degree Program", "short_term": "Short-term Program"}

    def get(self, request):
        return Response({"study_levels": self.STUDY_LEVELS, "program_types": self.PROGRAM_TYPES})


# ============================================================
# СТОРІНКИ САЙТУ
# ============================================================
def program_list_page(request):
    programs = (
        Program.objects.filter(is_approved=True)
        .select_related(*_PROGRAM_RELATED)
        .order_by("-created_at")
    )
    home_universities = (
        University.objects.filter(home_programs__is_approved=True).distinct().order_by("name_uk")
    )
    return render(request, "program-list.html", {
        "programs": programs,
        "home_universities": home_universities,
        "meta_title": "Study Abroad Programs | StudentAbroad",
        "meta_description": (
            "Browse exchange programs for Ukrainian students. Find Bachelor, Master, "
            "and PhD opportunities at universities worldwide."
        ),
    })


def program_detail_page(request, slug=None):
    """Slug URL renders the page; legacy ?id= URLs get a 301 to the slug URL."""
    if not slug:
        program_id = request.GET.get("id", "").strip()
        if not program_id.isdigit():
            return HttpResponsePermanentRedirect(reverse("program-list"))
        program = get_object_or_404(Program, pk=int(program_id), is_approved=True)
        redirect_url = program.get_absolute_url()
        query_params = request.GET.copy()
        query_params.pop("id", None)
        if query_params:
            redirect_url = f"{redirect_url}?{urlencode(query_params, doseq=True)}"
        return HttpResponsePermanentRedirect(redirect_url)

    program = get_object_or_404(
        Program.objects.select_related(*_PROGRAM_RELATED), slug=slug, is_approved=True
    )
    program_name = program.name_en or program.name_uk or "Program"
    description = (program.description_en or program.description_uk or "").strip()[:160]
    if not description:
        description = (
            f"Learn about {program_name} exchange program at StudentAbroad. "
            "Find details about requirements, deadlines, and application process."
        )
    return render(request, "programs-read-more.html", {
        "program": program,
        "useful_links": program.get_useful_links_combined(),
        "meta_title": f"{program_name} | StudentAbroad",
        "meta_description": description,
        "og_type": "article",
        "breadcrumbs": [
            {"name": "Home", "url": reverse("index")},
            {"name": "Programs", "url": reverse("program-list")},
            {"name": program_name, "url": program.get_absolute_url()},
        ],
    })


def _country_codes_matching(query):
    """Country codes whose English or Ukrainian name contains the query."""
    query = query.casefold()
    codes = set()
    for lang in ("en", "uk"):
        with translation.override(lang):
            codes.update(code for code, name in all_countries if query in str(name).casefold())
    return codes


def search_page(request):
    """Server-side program search (replaces client-side HTML scraping)."""
    query = " ".join(request.GET.get("q", "").split())[:100]
    programs = []
    if query:
        condition = (
            Q(name_uk__icontains=query) | Q(name_en__icontains=query)
            | Q(faculty_uk__icontains=query) | Q(faculty_en__icontains=query)
            | Q(description_uk__icontains=query) | Q(description_en__icontains=query)
            | Q(testimonial_uk__icontains=query) | Q(testimonial_en__icontains=query)
            | Q(study_level__icontains=query)
            | Q(university__name_uk__icontains=query) | Q(university__name_en__icontains=query)
            | Q(home_university__name_uk__icontains=query)
            | Q(home_university__name_en__icontains=query)
            | Q(university__location_uk__icontains=query)
            | Q(university__location_en__icontains=query)
        )
        if len(query) >= 3:
            codes = _country_codes_matching(query)
            if codes:
                condition |= Q(university__country__in=codes) | Q(home_university__country__in=codes)
        programs = list(
            Program.objects.filter(is_approved=True)
            .filter(condition)
            .select_related(*_PROGRAM_RELATED)
            .distinct()
            .order_by("-created_at")[:100]
        )
    return render(request, "search.html", {
        "query": query,
        "programs": programs,
        "meta_title": f"Search: {query} | StudentAbroad" if query else "Search | StudentAbroad",
        "meta_description": "Search study abroad programs shared by Ukrainian students.",
        "noindex": True,
    })


# ============================================================
# ФОРМА "SHARE MY PROGRAM"
# ============================================================
_FIELD_LIMITS = {
    # поле форми: (максимальна довжина, назва українською, назва англійською)
    "program_name": (200, "Назва програми", "Program name"),
    "inviting_uni_text": (200, "Університет прийому", "Inviting university"),
    "inviting_uni_details": (2000, "Деталі університету прийому", "Inviting university details"),
    "home_uni_text": (200, "Домашній університет", "Home university"),
    "home_uni_details": (2000, "Деталі домашнього університету", "Home university details"),
    "faculty": (100, "Факультет", "Faculty"),
    "faculty_details": (2000, "Деталі факультету", "Faculty details"),
    "level": (50, "Рівень навчання", "Study level"),
    "level_details": (2000, "Деталі рівня навчання", "Study level details"),
    "feedback": (5000, "Відгук", "Feedback"),
    "user_name": (100, "Ім'я", "Name"),
}

_STUDY_LEVEL_MAP = {
    "Bachelor": "Bachelor", "Бакалавр": "Bachelor",
    "Master": "Master", "Магістр": "Master",
    "PhD": "PhD", "PhD / Аспірантура": "PhD",
    "Other": "Other", "Інше": "Other",
}


def _error(message_uk, message_en, status=400, field=None):
    payload = {"status": "error", "message": f"{message_uk}\n{message_en}"}
    if field:
        payload["field"] = field
    return JsonResponse(payload, status=status)


def _fake_success():
    """Bots get the same answer as people, so they cannot tune their attempts."""
    return JsonResponse({"status": "success", "message": "Program added successfully"})


@never_cache
@require_http_methods(["GET", "POST"])
def share_program_page(request):
    if request.method == "POST":
        try:
            return _handle_share_program_post(request)
        except Exception:  # noqa: BLE001 - always answer the form with JSON
            logger.exception("Unhandled error in share_program_page")
            return _error(
                "Внутрішня помилка сервера. Спробуйте пізніше.",
                "Internal server error. Please try again later.",
                status=500,
            )

    universities = University.objects.filter(is_approved=True).order_by("name_uk")
    return render(request, "share-my-program.html", {
        "universities": universities,
        "form_token": protection.issue_form_token(),
        "field_limits": {name: limit for name, (limit, _, _) in _FIELD_LIMITS.items()},
        "meta_title": "Share Your Study Abroad Program | StudentAbroad",
        "meta_description": (
            "Studied abroad? Share your exchange program and help other Ukrainian students "
            "choose theirs."
        ),
    })


def _resolve_university(raw_id):
    """Return (university, error_response). raw_id is '', 'any' or a numeric id."""
    if raw_id in (None, ""):
        return None, None
    raw_id = str(raw_id).strip()
    if raw_id == "any":
        return None, None
    if not raw_id.isdigit():
        return None, _error("Університет не знайдено. Оберіть його зі списку ще раз.",
                            "University not found. Please select it from the list again.")
    university = University.objects.filter(pk=int(raw_id), is_approved=True).first()
    if university is None:
        return None, _error("Університет не знайдено. Оберіть його зі списку ще раз.",
                            "University not found. Please select it from the list again.")
    return university, None


def _university_details(raw_id, text, details):
    if str(raw_id or "").strip() == "any":
        return "ОБРАНО: Будь-який університет / Any University.\n" + details
    if raw_id:
        return details
    parts = []
    if text:
        parts.append(f"НОВА НАЗВА: {text}")
    if details:
        parts.append(f"ДЕТАЛІ: {details}")
    return "\n\n".join(parts)


def _handle_share_program_post(request):
    client_ip = get_client_ip(request)

    # 1. Загальний ліміт спроб з IP (захищає всі наступні перевірки, зокрема Turnstile)
    if protection.hit_limit(f"share_attempts:{client_ip}", settings.SHARE_FORM_MAX_ATTEMPTS_PER_HOUR):
        logger.warning("Share form: attempt limit exceeded from %s", client_ip)
        return _error("Забагато спроб. Спробуйте через годину.",
                      "Too many attempts. Please try again in an hour.", status=429)

    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error("Невірний формат даних.", "Invalid data format.")
    if not isinstance(data, dict):
        return _error("Невірний формат даних.", "Invalid data format.")

    # 2. Honeypot: приховане поле заповнюють лише боти
    if data.get("website"):
        logger.warning("Share form: honeypot triggered from %s", client_ip)
        return _fake_success()

    # 3. Підписаний серверний час завантаження форми
    token_state = protection.check_form_token(data.get("form_token"))
    if token_state == "invalid":
        return _error("Сторінка застаріла. Оновіть її та спробуйте ще раз.",
                      "The page has expired. Please refresh it and try again.")
    if token_state == "too_fast":
        logger.warning("Share form: submitted too fast from %s", client_ip)
        return _fake_success()

    # 4. Валідація полів
    fields = {}
    for name, (limit, label_uk, label_en) in _FIELD_LIMITS.items():
        value = data.get(name, "")
        if value is None:
            value = ""
        if not isinstance(value, str):
            return _error(f"Поле «{label_uk}» заповнене некоректно.",
                          f"The “{label_en}” field is invalid.", field=name)
        value = protection.clean_text(value)
        if len(value) > limit:
            return _error(f"Поле «{label_uk}» задовге (максимум {limit} символів).",
                          f"The “{label_en}” field is too long (max {limit} characters).", field=name)
        fields[name] = value

    inviting_id = data.get("inviting_uni_id")
    home_id = data.get("home_uni_id")
    required = [
        ("program_name", bool(fields["program_name"])),
        ("inviting_uni_text", bool(inviting_id or fields["inviting_uni_text"] or fields["inviting_uni_details"])),
        ("faculty", bool(fields["faculty"] or fields["faculty_details"])),
        ("level", bool(fields["level"] or fields["level_details"])),
        ("feedback", bool(fields["feedback"])),
    ]
    for name, ok in required:
        if not ok:
            _, label_uk, label_en = _FIELD_LIMITS[name]
            return _error(f"Заповніть поле «{label_uk}».", f"Please fill in “{label_en}”.", field=name)

    inviting_university, error = _resolve_university(inviting_id)
    if error:
        return error
    home_university, error = _resolve_university(home_id)
    if error:
        return error

    # 5. Ліміт успішних заявок з IP
    success_key = f"share_success:{client_ip}"
    if protection.is_over_limit(success_key, settings.SHARE_FORM_MAX_SUBMISSIONS_PER_HOUR):
        logger.warning("Share form: submission limit exceeded from %s", client_ip)
        return _error("Ви відправили забагато заявок. Спробуйте через годину.",
                      "You have sent too many submissions. Please try again in an hour.", status=429)

    # 6. Cloudflare Turnstile — найдорожча перевірка, тому остання
    if not protection.verify_turnstile(data.get("cf_turnstile_token"), client_ip):
        logger.warning("Share form: Turnstile verification failed from %s", client_ip)
        return _error("Перевірка безпеки не пройдена. Пройдіть перевірку ще раз і повторіть відправку.",
                      "Security check failed. Please complete the check again and resubmit.",
                      status=403, field="turnstile")

    program = Program(
        name_uk=fields["program_name"],
        university=inviting_university,
        university_details=_university_details(
            inviting_id, fields["inviting_uni_text"], fields["inviting_uni_details"]),
        home_university=home_university,
        home_university_details=_university_details(
            home_id, fields["home_uni_text"], fields["home_uni_details"]),
        faculty_uk=fields["faculty"] or "Other",
        faculty_details=fields["faculty_details"],
        study_level=_STUDY_LEVEL_MAP.get(fields["level"], "Other"),
        level_details=fields["level_details"],
        description_uk=fields["feedback"],
        submitted_by_name=fields["user_name"],
        is_approved=False,
    )
    with transaction.atomic():
        program.save()
    protection.hit_limit(success_key, settings.SHARE_FORM_MAX_SUBMISSIONS_PER_HOUR)
    logger.info("Share form: new program #%s submitted from %s", program.pk, client_ip)
    return JsonResponse({"status": "success", "message": "Program added successfully"})
