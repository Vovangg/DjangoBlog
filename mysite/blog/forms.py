from django import forms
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
        help_texts = {"slug": "Оставьте поле пустым, чтобы создать адрес из заголовка."}

    def clean_title(self):
        title = self.cleaned_data.get("title")
        if len(title) < 5:
            raise forms.ValidationError("Заголовок должен быть не короче 5 символов.")
        return title

class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["text"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}
