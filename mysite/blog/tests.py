from django.contrib.auth.models import User
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from .forms import CommentForm
from .models import Comment, Post


class AuthenticationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = User.objects.create_user("author", password="Study-Auth-11!2026")
        cls.other = User.objects.create_user("reader", password="Study-Auth-11!2026")
        cls.staff = User.objects.create_user("staff", is_staff=True)
        cls.post = Post.objects.create(
            title="Учебный пост", slug="study", body="Текст поста",
            is_published=True, author=cls.author,
        )

    def test_signup_logs_in_and_hashes_password(self):
        response = self.client.post(reverse("signup"), {
            "username": "student11", "email": "student11@example.com", "password1": "Study-Auth-11!2026",
            "password2": "Study-Auth-11!2026",
        })
        user = User.objects.get(username="student11")
        self.assertRedirects(response, reverse("post_list"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        self.assertTrue(user.check_password("Study-Auth-11!2026"))
        self.assertNotEqual(user.password, "Study-Auth-11!2026")

    def test_signup_rejects_invalid_data(self):
        for username, first, second in (
            ("new", "123", "123"),
            ("new", "Study-Auth-11!2026", "different"),
            ("author", "Study-Auth-11!2026", "Study-Auth-11!2026"),
        ):
            response = self.client.post(reverse("signup"), {
                "username": username, "email": "test@example.com", "password1": first, "password2": second,
            })
            self.assertTrue(response.context["form"].errors)
        self.assertEqual(User.objects.count(), 3)

    def test_login_next_and_post_logout(self):
        response = self.client.post(reverse("login"), {
            "username": "author", "password": "Study-Auth-11!2026",
            "next": reverse("post_create"),
        })
        self.assertRedirects(response, reverse("post_create"))
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("post_list"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_guest_cannot_change_posts_or_comment(self):
        for url in ("/blog/create/", "/blog/study/edit/", "/blog/study/delete/"):
            for method in (self.client.get, self.client.post):
                self.assertRedirects(method(url), f"/accounts/login/?next={url}")
        url = self.post.get_absolute_url()
        self.assertRedirects(self.client.post(url, {"text": "Текст"}), f"/accounts/login/?next={url}")
        self.assertEqual(Post.objects.count(), 1)
        self.assertFalse(Comment.objects.exists())

    def test_create_assigns_user_and_generates_unique_slug(self):
        self.client.force_login(self.author)
        for index in range(2):
            response = self.client.post(reverse("post_create"), {
                "title": "Новый пост", "slug": "", "body": "Текст",
                "is_published": "on", "author": self.other.pk,
            })
            post = Post.objects.filter(title="Новый пост").latest("pk")
            self.assertRedirects(response, post.get_absolute_url())
            self.assertEqual(post.author, self.author)
        self.assertEqual(Post.objects.filter(title="Новый пост").values("slug").distinct().count(), 2)

    def test_draft_visibility(self):
        self.client.force_login(self.author)
        response = self.client.post(reverse("post_create"), {
            "title": "Мой черновик", "slug": "draft", "body": "Черновик",
        })
        self.assertRedirects(response, "/blog/draft/")
        for user in (None, self.other):
            self.client.logout()
            if user:
                self.client.force_login(user)
            self.assertEqual(self.client.get("/blog/draft/").status_code, 404)
            self.assertNotContains(self.client.get(reverse("post_list")), "Мой черновик")
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/blog/draft/").status_code, 200)

    def test_other_user_cannot_edit_or_delete(self):
        self.client.force_login(self.other)
        for url in ("/blog/study/edit/", "/blog/study/delete/"):
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url, {"title": "Изменён"}).status_code, 403)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, "Учебный пост")

    def test_author_can_edit_and_delete(self):
        self.client.force_login(self.author)
        response = self.client.post("/blog/study/edit/", {
            "title": "Исправленный пост", "slug": "study", "body": "Новый текст",
            "is_published": "on", "author": self.other.pk,
        })
        self.assertRedirects(response, self.post.get_absolute_url())
        self.post.refresh_from_db()
        self.assertEqual(self.post.author, self.author)
        self.assertEqual(self.post.title, "Исправленный пост")
        self.assertEqual(self.client.get("/blog/study/delete/").status_code, 200)
        self.assertTrue(Post.objects.filter(pk=self.post.pk).exists())
        self.assertRedirects(self.client.post("/blog/study/delete/"), reverse("post_list"))
        self.assertFalse(Post.objects.filter(pk=self.post.pk).exists())

    def test_comment_assigns_user_and_displays_authors(self):
        self.client.force_login(self.other)
        response = self.client.post(self.post.get_absolute_url(), {
            "text": "Проверочный комментарий", "author": self.author.pk,
        })
        self.assertRedirects(response, self.post.get_absolute_url())
        comment = Comment.objects.get()
        self.assertEqual(comment.author, self.other)
        self.assertEqual(comment.post, self.post)
        response = self.client.get(self.post.get_absolute_url())
        self.assertContains(response, "Автор: author")
        self.assertContains(response, "<strong>reader</strong>", html=True)
        self.assertNotIn("author", CommentForm().fields)
        self.assertEqual(self.author.posts.get(), self.post)
        response = self.client.post(self.post.get_absolute_url(), {"text": ""})
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(Comment.objects.count(), 1)

    def test_legacy_post_and_staff_access(self):
        self.post.author = None
        self.post.legacy_author = "Прежний автор"
        self.post.save()
        self.assertContains(self.client.get(self.post.get_absolute_url()), "Прежний автор")
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/blog/study/edit/").status_code, 200)

    def test_csrf_is_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.author)
        self.assertEqual(client.post(reverse("logout")).status_code, 403)
        self.assertEqual(client.post(self.post.get_absolute_url(), {"text": "Текст"}).status_code, 403)


class AuthorMigrationTests(TransactionTestCase):
    def test_legacy_data_survives_migration(self):
        executor = MigrationExecutor(connection)
        executor.migrate([("blog", "0004_comment")])
        old_apps = executor.loader.project_state([
            ("blog", "0004_comment"), ("auth", "0012_alter_user_first_name_max_length"),
        ]).apps
        OldPost = old_apps.get_model("blog", "Post")
        OldComment = old_apps.get_model("blog", "Comment")
        OldUser = old_apps.get_model("auth", "User")
        user = OldUser.objects.create(username="known_author")
        post = OldPost.objects.create(title="Старый пост", slug="legacy", body="Сохранённый текст", author="Прежний автор")
        comment = OldComment.objects.create(post=post, author="known_author", text="Старый комментарий")
        try:
            MigrationExecutor(connection).migrate([("blog", "0005_user_authors")])
            new_post = Post.objects.get(pk=post.pk)
            new_comment = Comment.objects.get(pk=comment.pk)
            self.assertEqual(new_post.legacy_author, "Прежний автор")
            self.assertIsNone(new_post.author)
            self.assertEqual(new_post.body, "Сохранённый текст")
            self.assertEqual(new_comment.author_id, user.pk)
            self.assertEqual(new_comment.legacy_author, "known_author")
            self.assertEqual(new_comment.text, "Старый комментарий")
        finally:
            MigrationExecutor(connection).migrate([("blog", "0005_user_authors")])
