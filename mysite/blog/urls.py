from django.urls import path, register_converter

from . import views


class UnicodeSlugConverter:
    regex = r"[-\w]+"

    def to_python(self, value):
        return value

    def to_url(self, value):
        return value


register_converter(UnicodeSlugConverter, "uslug")

app_name = "blog"

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("blog/", views.post_list, name="post_list"),
    path("blog/create/", views.post_create, name="post_create"),
    path("<int:year>/<int:month>/<int:day>/<uslug:slug>/", views.post_detail, name="post_detail"),
    path("<int:year>/<int:month>/<int:day>/<uslug:slug>/edit/", views.post_edit, name="post_edit"),
    path("<int:year>/<int:month>/<int:day>/<uslug:slug>/delete/", views.post_delete, name="post_delete"),
    #старые ссылки продолжают работать после перехода на адреса с датой
    path("blog/<uslug:slug>/edit/", views.post_edit),
    path("blog/<uslug:slug>/delete/", views.post_delete),
    path("blog/<uslug:slug>/", views.post_detail),
]
