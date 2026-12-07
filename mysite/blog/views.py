from datetime import date

from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import render, redirect, get_object_or_404
from .models import Post
from .forms import PostForm, CommentForm


def home(request):
    context = {}
    return render(request, "blog/home.html", context)


def post_list(request):
    query = request.GET.get("q", "").strip()
    posts_qs = Post.objects.filter(is_published=True).select_related("author").order_by("-created_at")

    if query:
        #ищем по заголовку или тексту
        posts_qs = posts_qs.filter(
            Q(title__icontains=query) | Q(body__icontains=query)
        )

    #разбиваем по 5 на страницу
    paginator = Paginator(posts_qs, 5) 
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    context = {
        "posts": page_obj,
        "page_obj": page_obj,
        "page_numbers": paginator.get_elided_page_range(page_obj.number),
        "query": query,
    }
    return render(request, "blog/post_list.html", context)


def _post_by_url(posts, slug, year, month, day):
    if year is not None:
        try:
            created_date = date(year, month, day)
        except ValueError as exc:
            raise Http404("Некорректная дата записи") from exc
        posts = posts.filter(created_at__date=created_date)
    return get_object_or_404(posts, slug=slug)


def _legacy_redirect(request, year, url):
    if year is None and request.method in ("GET", "HEAD"):
        query = request.GET.urlencode()
        return redirect(f"{url}?{query}" if query else url, permanent=True)


def post_detail(request, slug, year=None, month=None, day=None):
    posts = Post.objects.select_related("author")
    if request.user.is_authenticated:
        if not request.user.is_staff:
            posts = posts.filter(Q(is_published=True) | Q(author=request.user))
    else:
        posts = posts.filter(is_published=True)
    post = _post_by_url(posts, slug, year, month, day)
    canonical_url = request.build_absolute_uri(post.get_absolute_url())
    old_url_redirect = _legacy_redirect(request, year, post.get_absolute_url())
    if old_url_redirect:
        return old_url_redirect
    comments = post.comments.select_related("author").order_by("-created_at")
    
    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.post = post
            comment.author = request.user
            comment.save()
            return redirect(post)
    else:
        form = CommentForm()

    #добавляем в контекст похожие посты
    similar = Post.objects.filter(is_published=True).exclude(pk=post.pk).order_by("-created_at")[:3]
    
    context = {
        "post": post,
        "comments": comments,
        "form": form,
        "similar": similar,
        "canonical_url": canonical_url,
    }
    return render(request, "blog/post_detail.html", context)


def about(request):
    context = {}
    return render(request, "blog/about.html", context)

@login_required
def post_create(request):
    if request.method == "POST":
        form = PostForm(request.POST)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            return redirect(post)
    else:
        form = PostForm()
    
    context = {"form": form}
    return render(request, "blog/post_form.html", context)

@login_required
def post_edit(request, slug, year=None, month=None, day=None):
    post = _post_by_url(Post.objects.all(), slug, year, month, day)
    if post.author_id != request.user.pk and not request.user.is_staff:
        raise PermissionDenied

    old_url_redirect = _legacy_redirect(request, year, post.get_edit_url())
    if old_url_redirect:
        return old_url_redirect

    if request.method == "POST":
        form = PostForm(request.POST, instance=post)
        if form.is_valid():
            post = form.save()
            return redirect(post)
    else:
        form = PostForm(instance=post)

    context = {"form": form, "post": post}
    return render(request, "blog/post_form_edit.html", context)

@login_required
def post_delete(request, slug, year=None, month=None, day=None):
    post = _post_by_url(Post.objects.all(), slug, year, month, day)
    if post.author_id != request.user.pk and not request.user.is_staff:
        raise PermissionDenied

    old_url_redirect = _legacy_redirect(request, year, post.get_delete_url())
    if old_url_redirect:
        return old_url_redirect

    if request.method == "POST":
        post.delete()
        return redirect("blog:post_list")

    context = {"post": post}
    return render(request, "blog/post_confirm_delete.html", context)
