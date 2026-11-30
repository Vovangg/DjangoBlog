from contextlib import redirect_stdout
from io import StringIO
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from django.contrib.auth.models import User
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import resolve, reverse

from . import views
from .forms import SignUpForm
from .models import Profile


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AccountsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            "student12", email="student12@example.com", password="Old-Study-12!2026",
        )

    def request_reset(self, email="student12@example.com"):
        response = self.client.post(reverse("password_reset"), {"email": email})
        self.assertRedirects(response, reverse("password_reset_done"))
        return response

    def reset_link(self):
        self.request_reset()
        url = re.search(r"http://testserver/\S+", mail.outbox[-1].body).group()
        return urlsplit(url).path

    def test_signup_is_handled_by_accounts_and_requires_email(self):
        self.assertIs(resolve("/accounts/signup/").func, views.signup)
        response = self.client.get(reverse("signup"))
        self.assertIsInstance(response.context["form"], SignUpForm)
        self.assertTrue(response.context["form"].fields["email"].required)
        for email in ("", "incorrect-email"):
            response = self.client.post(reverse("signup"), {
                "username": "new_student", "email": email,
                "password1": "New-Study-12!2026", "password2": "New-Study-12!2026",
            })
            self.assertIn("email", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="new_student").exists())

    def test_signup_saves_email_and_logs_user_in(self):
        response = self.client.post(reverse("signup"), {
            "username": "new_student", "email": "new_student@example.com",
            "password1": "New-Study-12!2026", "password2": "New-Study-12!2026",
        })
        self.assertRedirects(response, reverse("post_list"))
        user = User.objects.get(username="new_student")
        self.assertEqual(user.email, "new_student@example.com")
        self.assertTrue(user.check_password("New-Study-12!2026"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_auth_pages_use_project_templates(self):
        for name, template in (
            ("login", "login.html"), ("signup", "signup.html"),
            ("password_reset", "password_reset_form.html"),
            ("password_reset_done", "password_reset_done.html"),
            ("password_reset_complete", "password_reset_complete.html"),
        ):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, "registration/" + template)
                self.assertContains(response, "Учебный сайт по Django")
        self.assertContains(self.client.get(reverse("login")), "Забыли пароль?")

    def test_reset_sends_email_with_correct_recipient_and_link(self):
        link = self.reset_link()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertEqual(mail.outbox[0].from_email, "admin@example.com")
        self.assertIn("student12", mail.outbox[0].body)
        self.assertIn("Сброс пароля", mail.outbox[0].subject)
        response = self.client.get(link, follow=True)
        self.assertTrue(response.context["validlink"])
        self.assertTemplateUsed(response, "registration/password_reset_confirm.html")

    def test_password_reset_allows_new_password_and_rejects_old_one(self):
        link = self.reset_link()
        response = self.client.get(link, follow=True)
        form_url = response.request["PATH_INFO"]
        response = self.client.post(form_url, {
            "new_password1": "Changed-Study-12!2026", "new_password2": "Changed-Study-12!2026",
        })
        self.assertRedirects(response, reverse("password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Changed-Study-12!2026"))
        self.assertFalse(self.client.login(username="student12", password="Old-Study-12!2026"))
        self.assertTrue(self.client.login(username="student12", password="Changed-Study-12!2026"))
        response = self.client.get(link, follow=True)
        self.assertFalse(response.context["validlink"])

    def test_weak_or_mismatched_new_password_is_rejected(self):
        link = self.reset_link()
        response = self.client.get(link, follow=True)
        for first, second in (("123", "123"), ("Changed-Study-12!2026", "different")):
            response = self.client.post(response.request["PATH_INFO"], {
                "new_password1": first, "new_password2": second,
            })
            self.assertTrue(response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Old-Study-12!2026"))

    def test_unknown_inactive_or_unusable_account_does_not_send_email(self):
        inactive = User.objects.create_user("inactive", email="inactive@example.com", password="Test-12!2026", is_active=False)
        unusable = User.objects.create_user("unusable", email="unusable@example.com")
        for email in ("unknown@example.com", inactive.email, unusable.email):
            self.request_reset(email)
        self.assertEqual(len(mail.outbox), 0)

    def test_invalid_email_does_not_send_email(self):
        response = self.client.post(reverse("password_reset"), {"email": "not-email"})
        self.assertIn("email", response.context["form"].errors)
        self.assertEqual(len(mail.outbox), 0)

    def test_invalid_and_expired_links(self):
        response = self.client.get(reverse("password_reset_confirm", kwargs={"uidb64": "bad", "token": "bad"}))
        self.assertFalse(response.context["validlink"])
        self.assertContains(response, "недействительна или устарела")
        link = self.reset_link()
        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            response = self.client.get(link, follow=True)
        self.assertFalse(response.context["validlink"])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
    def test_console_backend_prints_reset_email(self):
        output = StringIO()
        with redirect_stdout(output):
            self.request_reset()
        self.assertIn("To: student12@example.com", output.getvalue())
        self.assertRegex(output.getvalue(), r"http://testserver/accounts/reset/[^/]+/[^/]+/")

    def test_signup_and_reset_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse("signup"), {}).status_code, 403)
        self.assertEqual(client.post(reverse("password_reset"), {"email": self.user.email}).status_code, 403)


class ProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("profile_owner", email="owner@example.com", password="Study-13!2026")
        cls.other = User.objects.create_user("another_user", email="another@example.com")

    def setUp(self):
        self.media = TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        self.media_settings = override_settings(MEDIA_ROOT=self.media.name)
        self.media_settings.enable()
        self.addCleanup(self.media_settings.disable)

    def profile_data(self, **overrides):
        data = {
            "first_name": "Владимир", "last_name": "Игнатушин", "email": "updated@example.com",
            "bio": "Изучаю Django", "location": "Москва", "birth_date": "2005-04-15",
        }
        data.update(overrides)
        return data

    def test_profile_created_once_and_user_save_restores_missing_profile(self):
        self.assertEqual(Profile.objects.filter(user=self.user).count(), 1)
        self.user.first_name = "Новое имя"
        self.user.save()
        self.assertEqual(Profile.objects.filter(user=self.user).count(), 1)
        Profile.objects.filter(user=self.user).delete()
        self.user.save()
        self.assertTrue(Profile.objects.filter(user=self.user).exists())

    def test_signup_creates_profile(self):
        response = self.client.post(reverse("signup"), {
            "username": "new_profile", "email": "new@example.com",
            "password1": "Study-13!2026", "password2": "Study-13!2026",
        })
        self.assertRedirects(response, reverse("post_list"))
        self.assertTrue(Profile.objects.filter(user__username="new_profile").exists())

    def test_guests_cannot_open_or_edit_profile(self):
        for name in ("profile", "profile_edit"):
            url = reverse(name)
            for method in (self.client.get, self.client.post):
                self.assertRedirects(method(url), f"{reverse('login')}?next={url}")

    def test_profile_shows_current_user_and_default_avatar(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("profile"))
        self.assertContains(response, "Профиль пользователя profile_owner")
        self.assertContains(response, "/media/avatars/default_avatar.png")
        self.assertContains(response, "Мой профиль")
        self.assertContains(response, "Не указана")
        self.assertNotContains(response, "another@example.com")

    def test_view_restores_missing_profile(self):
        self.client.force_login(self.user)
        Profile.objects.filter(user=self.user).delete()
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)
        self.assertTrue(Profile.objects.filter(user=self.user).exists())

    def test_update_changes_only_current_user(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("profile_edit"), self.profile_data(
            user=self.other.pk, username="hacked", is_staff="on", is_superuser="on",
        ))
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.user.first_name, "Владимир")
        self.assertEqual(self.user.email, "updated@example.com")
        self.assertEqual(self.user.username, "profile_owner")
        self.assertFalse(self.user.is_staff)
        self.assertFalse(self.user.is_superuser)
        self.assertEqual(self.other.email, "another@example.com")
        self.assertEqual(self.user.profile.location, "Москва")
        self.assertEqual(str(self.user.profile.birth_date), "2005-04-15")
        self.assertContains(self.client.get(reverse("profile")), "15.04.2005")

    def test_invalid_profile_does_not_save_valid_user_data(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("profile_edit"), self.profile_data(birth_date="wrong-date"))
        self.assertIn("birth_date", response.context["p_form"].errors)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "owner@example.com")
        self.assertEqual(self.user.profile.location, "")

    def test_invalid_email_does_not_save_valid_profile_data(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("profile_edit"), self.profile_data(email="not-email"))
        self.assertIn("email", response.context["u_form"].errors)
        self.assertEqual(Profile.objects.get(user=self.user).location, "")

    def test_optional_fields_can_be_left_empty(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("profile_edit"), self.profile_data(
            bio="", location="", birth_date="", first_name="", last_name="",
        ))
        self.assertRedirects(response, reverse("profile"))
        self.assertIsNone(Profile.objects.get(user=self.user).birth_date)

    def test_avatar_upload_and_edit_without_replacement(self):
        from PIL import Image
        from io import BytesIO
        image = BytesIO()
        Image.new("RGB", (40, 40), "blue").save(image, format="PNG")
        self.client.force_login(self.user)
        upload = SimpleUploadedFile("avatar.png", image.getvalue(), content_type="image/png")
        response = self.client.post(reverse("profile_edit"), self.profile_data(avatar=upload))
        self.assertRedirects(response, reverse("profile"))
        profile = Profile.objects.get(user=self.user)
        filename = profile.avatar.name
        self.assertTrue(Path(profile.avatar.path).is_file())
        self.assertTrue(filename.startswith("avatars/"))
        self.assertContains(self.client.get(reverse("profile")), profile.avatar.url)
        self.assertRedirects(self.client.post(reverse("profile_edit"), self.profile_data()), reverse("profile"))
        self.assertEqual(Profile.objects.get(user=self.user).avatar.name, filename)

    def test_non_image_avatar_is_rejected(self):
        self.client.force_login(self.user)
        upload = SimpleUploadedFile("fake.png", b"not an image", content_type="image/png")
        response = self.client.post(reverse("profile_edit"), self.profile_data(avatar=upload))
        self.assertIn("avatar", response.context["p_form"].errors)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "owner@example.com")
        self.assertFalse(Profile.objects.get(user=self.user).avatar)

    def test_profile_edit_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(reverse("profile_edit"), self.profile_data()).status_code, 403)

    def test_user_deletion_cascades_to_profile(self):
        user_id = self.user.pk
        self.user.delete()
        self.assertFalse(Profile.objects.filter(user_id=user_id).exists())


class ProfileMigrationTests(TransactionTestCase):
    def test_existing_users_receive_profiles(self):
        executor = MigrationExecutor(connection)
        executor.migrate([("accounts", "0001_initial")])
        old_apps = executor.loader.project_state([("accounts", "0001_initial")]).apps
        OldUser = old_apps.get_model("auth", "User")
        user = OldUser.objects.create(username="existing_account", email="existing@example.com")
        try:
            MigrationExecutor(connection).migrate([("accounts", "0002_existing_profiles")])
            self.assertTrue(Profile.objects.filter(user_id=user.pk).exists())
            self.assertEqual(User.objects.get(pk=user.pk).email, "existing@example.com")
        finally:
            MigrationExecutor(connection).migrate([("accounts", "0002_existing_profiles")])
