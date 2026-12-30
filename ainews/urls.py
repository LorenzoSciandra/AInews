from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from apps.public.languages import choose_language
from apps.public.llms import llms_txt
from apps.public.sitemaps import sitemap

admin.site.site_header = "AI News · amministrazione"
admin.site.site_title = "AI News"
admin.site.index_title = "Dati della redazione"

urlpatterns = [
    path("lingua/", choose_language, name="choose_language"),
    path("redazione/", include("apps.newsroom.urls")),
    path("redazione/esci/", auth_views.LogoutView.as_view(next_page="/"), name="logout"),
    path("admin/", admin.site.urls),
    path("llms.txt", llms_txt, name="llms"),
    path("sitemap.xml", sitemap, name="sitemap"),
    path("news-sitemap.xml", sitemap, {"news": True}, name="news_sitemap"),
] + i18n_patterns(path("", include("apps.public.urls")), prefix_default_language=False)
