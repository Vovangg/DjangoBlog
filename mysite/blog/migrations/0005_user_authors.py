from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def link_existing_users(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    database = schema_editor.connection.alias
    for user in User.objects.using(database).all():
        for name in ("Post", "Comment"):
            Model = apps.get_model("blog", name)
            Model.objects.using(database).filter(legacy_author=user.username).update(author_id=user.pk)


def preserve_usernames(apps, schema_editor):
    database = schema_editor.connection.alias
    for name in ("Post", "Comment"):
        Model = apps.get_model("blog", name)
        for item in Model.objects.using(database).filter(author__isnull=False).select_related("author"):
            item.legacy_author = item.author.username
            item.save(using=database, update_fields=["legacy_author"])


class Migration(migrations.Migration):
    dependencies = [
        ("blog", "0004_comment"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameField(model_name="post", old_name="author", new_name="legacy_author"),
        migrations.RenameField(model_name="comment", old_name="author", new_name="legacy_author"),
        migrations.AlterField(
            model_name="post", name="legacy_author",
            field=models.CharField("Прежнее имя автора", max_length=100, blank=True, default=""),
        ),
        migrations.AlterField(
            model_name="comment", name="legacy_author",
            field=models.CharField("Прежнее имя автора", max_length=100, blank=True, default=""),
        ),
        migrations.AddField(
            model_name="post", name="author",
            field=models.ForeignKey(
                to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.CASCADE,
                related_name="posts", verbose_name="Автор", null=True, blank=True,
            ),
        ),
        migrations.AddField(
            model_name="comment", name="author",
            field=models.ForeignKey(
                to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.CASCADE,
                related_name="comments", verbose_name="Автор", null=True, blank=True,
            ),
        ),
        migrations.RunPython(link_existing_users, preserve_usernames),
    ]
