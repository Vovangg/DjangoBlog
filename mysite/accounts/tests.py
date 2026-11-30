from contextlib import redirect_stdout
from io import StringIO
import re
from urllib.parse import urlsplit

from django.contrib.auth.models import User
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import resolve, reverse

from . import views
from .forms import SignUpForm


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
