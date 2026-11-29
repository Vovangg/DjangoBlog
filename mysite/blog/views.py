from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.core.paginator import Paginator
from django.shortcuts import render, redirect, get_object_or_404
from .models import Post
from .forms import PostForm, CommentForm


def signup(request):
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("post_list")
    else:
        form = UserCreationForm()
    return render(request, "registration/signup.html", {"form": form})


def home(request):
    context = {}
    return render(request, "blog/home.html", context)


def post_list(request):
    query = request.GET.get("q", "").strip()
    posts_qs = Post.objects.filter(is_published=True).order_by("-created_at")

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
        "query": query,
    }
    return render(request, "blog/post_list.html", context)


def post_detail(request, slug):
    posts = Post.objects.select_related("author")
    if request.user.is_authenticated:
        if not request.user.is_staff:
            posts = posts.filter(Q(is_published=True) | Q(author=request.user))
    else:
        posts = posts.filter(is_published=True)
    post = get_object_or_404(posts, slug=slug)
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
            return redirect("post_detail", slug=post.slug)
    else:
        form = CommentForm()

    #добавляем в контекст похожие посты
    similar = Post.objects.filter(is_published=True).exclude(pk=post.pk).order_by("-created_at")[:3]
    
    context = {
        "post": post,
        "comments": comments,
        "form": form,
        "similar": similar,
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
            return redirect("post_detail", slug=post.slug)
    else:
        form = PostForm()
    
    context = {"form": form}
    return render(request, "blog/post_form.html", context)

@login_required
def post_edit(request, slug):
    post = get_object_or_404(Post, slug=slug)
    if post.author_id != request.user.pk and not request.user.is_staff:
        raise PermissionDenied

    if request.method == "POST":
        form = PostForm(request.POST, instance=post)
        if form.is_valid():
            post = form.save()
            return redirect("post_detail", slug=post.slug)
    else:
        form = PostForm(instance=post)

    context = {"form": form, "post": post}
    return render(request, "blog/post_form_edit.html", context)

@login_required
def post_delete(request, slug):
    post = get_object_or_404(Post, slug=slug)
    if post.author_id != request.user.pk and not request.user.is_staff:
        raise PermissionDenied

    if request.method == "POST":
        post.delete()
        return redirect("post_list")

    context = {"post": post}
    return render(request, "blog/post_confirm_delete.html", context)
