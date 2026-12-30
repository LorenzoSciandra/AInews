"""Indirizzi canonici, distinti per lingua, e ultime 48 ore per Google News."""

from datetime import timedelta
from xml.etree import ElementTree as ET

from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override

from apps.library.models import LearningPath
from apps.newsroom.models import Entity, Question, Story

from .languages import available_languages, local, localized_path, question_texts

NEWS = "http://www.google.com/schemas/sitemap-news/0.9"
ET.register_namespace("news", NEWS)


def sitemap(request, news=False):
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")

    def add(path, story=None, texts=None, lastmod=None):
        rev = story.published_revision if story else None
        lastmod = rev.published_at if rev else lastmod
        for code in available_languages(rev, texts):
            if news and len(root) >= 1000:
                return
            node = ET.SubElement(root, "url")
            ET.SubElement(node, "loc").text = settings.SITE_URL + localized_path(path, code)
            if lastmod:
                ET.SubElement(node, "lastmod").text = lastmod.isoformat()
            if news:
                article = ET.SubElement(node, f"{{{NEWS}}}news")
                pub = ET.SubElement(article, f"{{{NEWS}}}publication")
                ET.SubElement(pub, f"{{{NEWS}}}name").text = "AI News"
                ET.SubElement(pub, f"{{{NEWS}}}language").text = code
                ET.SubElement(
                    article, f"{{{NEWS}}}publication_date"
                ).text = story.first_published_at.isoformat()
                with override(code):
                    ET.SubElement(article, f"{{{NEWS}}}title").text = local(rev.title)

    stories = Story.objects.public().exclude(collection=Story.Collection.SYNTHETIC)
    if news:
        now = timezone.now()
        stories = (
            stories.current_affairs()
            .filter(first_published_at__range=(now - timedelta(days=2), now))
            .order_by("-first_published_at")[:1000]
        )
    else:
        for route in ["today", "explore", "learn", "dossier_list", "sources", "corrections"]:
            add(reverse("public:" + route))
        for slug in Entity.objects.filter(stories__in=stories).values_list("slug", flat=True).distinct():
            add(reverse("public:dossier", args=[slug]))
        questions = Question.objects.filter(published_version__isnull=False)
        for q in questions.select_related("published_version"):
            v = q.published_version
            add(q.get_absolute_url(), texts=question_texts(q, v), lastmod=v.published_at)
        for slug in LearningPath.objects.values_list("slug", flat=True):
            add(reverse("public:path", args=[slug]))
    for story in stories.select_related("published_revision").iterator():
        add(story.get_absolute_url(), story)
    return HttpResponse(
        ET.tostring(root, encoding="utf-8", xml_declaration=True), content_type="application/xml"
    )
