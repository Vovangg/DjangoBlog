from django.contrib.auth.models import User
from django.db import models, router
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify


class Post(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(
        max_length=200, unique=True, blank=True, allow_unicode=True,
        unique_for_date="created_at",
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_published = models.BooleanField(default=False)
    legacy_author = models.CharField("Прежнее имя автора", max_length=100, blank=True, default="")
    author = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="posts",
        verbose_name="Автор", null=True, blank=True,
    )

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            database = kwargs.get("using") or router.db_for_write(type(self), instance=self)
            posts = type(self).objects.using(database).exclude(pk=self.pk)
            max_length = self._meta.get_field("slug").max_length
            base = slugify(self.title, allow_unicode=True) or "post"
            self.slug = base[:max_length]
            number = 2
            while posts.filter(slug=self.slug).exists():
                suffix = f"-{number}"
                self.slug = f"{base[:max_length - len(suffix)]}{suffix}"
                number += 1
            if kwargs.get("update_fields"):
                kwargs["update_fields"] = {*kwargs["update_fields"], "slug"}
        super().save(*args, **kwargs)

    def _dated_url(self, name):
        created = timezone.localtime(self.created_at) if timezone.is_aware(self.created_at) else self.created_at
        return reverse(name, kwargs={
            "year": created.year, "month": f"{created.month:02}", "day": f"{created.day:02}",
            "slug": self.slug,
        })

    def get_absolute_url(self):
        return self._dated_url("blog:post_detail")

    def get_edit_url(self):
        return self._dated_url("blog:post_edit")

    def get_delete_url(self):
        return self._dated_url("blog:post_delete")

class Comment(models.Model):
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name="Пост",
    )
    legacy_author = models.CharField("Прежнее имя автора", max_length=100, blank=True, default="")
    author = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="comments",
        verbose_name="Автор", null=True, blank=True,
    )
    text = models.TextField("Текст комментария")
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    def __str__(self):
        return f"Комментарий от {self.author}"
