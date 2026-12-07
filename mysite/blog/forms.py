from django import forms
from django.utils.text import slugify
from .models import Post, Comment


class PostForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = ["title", "slug", "body", "is_published"]
        labels = {
            "title": "Заголовок", "slug": "Адрес поста", "body": "Текст",
            "is_published": "Опубликовано",
        }
        widgets = {"body": forms.Textarea(attrs={"rows": 6})}

    def clean_title(self):
        title = self.cleaned_data.get("title")
        if len(title) < 5:
            raise forms.ValidationError("Заголовок должен быть не короче 5 символов.")
        return title

    def clean_slug(self):
        slug = self.cleaned_data.get("slug")
        if slug:
            return slug
        #создаём свободный адрес, если поле slug оставлено пустым
        base = slugify(self.cleaned_data.get("title", ""))[:180] or "post"
        slug = base
        number = 2
        posts = Post.objects.exclude(pk=self.instance.pk)
        while posts.filter(slug=slug).exists():
            slug = f"{base}-{number}"
            number += 1
        return slug

class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["text"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}
