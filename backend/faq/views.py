import logging

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .models import FAQItem

logger = logging.getLogger(__name__)


def _published_faqs():
    return FAQItem.objects.filter(is_published=True).prefetch_related("categories").order_by("order", "-created_at")


@require_GET
def faq_list(request):
    """Public JSON list of published FAQ items: /faq/api/faq/?lang=en|ua|uk"""
    lang = request.GET.get("lang", "en")
    if lang == "uk":
        lang = "ua"
    if lang not in ("en", "ua"):
        lang = "en"
    suffix = "" if lang == "en" else "_ua"

    result = []
    for item in _published_faqs():
        result.append({
            "id": item.id,
            "question": getattr(item, f"question_{lang}"),
            "answer": getattr(item, f"answer_{lang}"),
            "categories": [
                {"id": category.id, "name": getattr(category, f"name_{lang}")}
                for category in item.categories.all()
            ],
            "author": getattr(item, f"author{suffix}"),
            "editor": getattr(item, f"editor{suffix}"),
            "created_at": item.created_at.strftime("%d/%m/%Y"),
            "updated_at": item.updated_at.strftime("%d/%m/%Y"),
        })
    return JsonResponse({"faq_items": result, "status": "success", "language": lang})


def faq_page_view(request):
    return render(request, "faq.html", {
        "faqs": _published_faqs(),
        "meta_title": "FAQ - Frequently Asked Questions | StudentAbroad",
        "meta_description": (
            "Get answers to common questions about studying abroad, exchange programs, "
            "and application processes."
        ),
    })
