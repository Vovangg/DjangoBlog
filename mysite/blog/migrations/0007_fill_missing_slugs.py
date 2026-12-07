from django.db import migrations
from django.utils.text import slugify


def fill_missing_slugs(apps, schema_editor):
    Post = apps.get_model("blog", "Post")
    posts = Post.objects.using(schema_editor.connection.alias)
    max_length = Post._meta.get_field("slug").max_length
    for post in posts.filter(slug="").order_by("pk"):
        base = slugify(post.title, allow_unicode=True) or "post"
        slug = base[:max_length]
        number = 2
        while posts.filter(slug=slug).exists():
            suffix = f"-{number}"
            slug = f"{base[:max_length - len(suffix)]}{suffix}"
            number += 1
        posts.filter(pk=post.pk).update(slug=slug)


class Migration(migrations.Migration):
    dependencies = [("blog", "0006_seo_slug")]
    operations = [migrations.RunPython(fill_missing_slugs, migrations.RunPython.noop)]
