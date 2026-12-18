from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.SiteLoginView.as_view(), name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("profile/", views.profile, name="profile"),
    path("profile/edit/", views.edit_profile, name="edit_profile"),
    path("profile/photo/remove/", views.remove_avatar, name="remove_avatar"),
    path("favorites/", views.favorites, name="favorites"),
    path("favorites/<int:movie_id>/toggle/", views.toggle_favorite, name="toggle_favorite"),
    path("bookmarks/", views.bookmarks, name="bookmarks"),
    path("bookmarks/<int:movie_id>/toggle/", views.toggle_bookmark, name="toggle_bookmark"),
    path("reviews/", views.my_reviews, name="my_reviews"),
    path("team/", views.team, name="team"),
    path("team/<int:user_id>/", views.team_member, name="team_member"),
    path("team/<int:user_id>/staff/", views.toggle_staff, name="toggle_staff"),
]
