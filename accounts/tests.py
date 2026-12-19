from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.forms import ProfileForm
from accounts.models import Bookmark, Profile
from main.testing import SiteTestCase, image

User = get_user_model()


class RegistrationTests(SiteTestCase):
    def test_register_makes_user_and_profile_and_logs_in(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "noura", "first_name": "Noura", "last_name": "Alqahtani", "email": "Noura@Example.com",
            "password1": "Popcorn-Night-77", "password2": "Popcorn-Night-77"})
        self.assertRedirects(response, reverse("accounts:profile"))
        user = User.objects.get(username="noura")
        self.assertEqual(user.email, "noura@example.com")
        self.assertTrue(Profile.objects.filter(user=user).exists())          # OneToOne made by the signal
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.id)  # logged in

    def test_register_rejects_used_email_and_bad_passwords(self):
        self.make_user("sara", email="sara@example.com")
        response = self.client.post(reverse("accounts:register"), {
            "username": "sara2", "first_name": "Sara", "last_name": "A", "email": "SARA@example.com",
            "password1": "123", "password2": "456"})
        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertIn("email", form.errors)
        self.assertIn("password2", form.errors)
        self.assertFalse(User.objects.filter(username="sara2").exists())

    def test_name_with_numbers_is_rejected(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "x1", "first_name": "R2D2", "last_name": "Bot", "email": "x1@example.com",
            "password1": "Popcorn-Night-77", "password2": "Popcorn-Night-77"})
        self.assertIn("first_name", response.context["form"].errors)


class LoginLogoutTests(SiteTestCase):
    def test_login_and_logout(self):
        self.make_user("sara")
        response = self.client.post(reverse("accounts:login"), {"username": "sara", "password": "Cinema-Pass-2026"})
        self.assertRedirects(response, reverse("accounts:profile"))
        response = self.client.get(reverse("main:home"))
        self.assertEqual(response.context["user"].username, "sara")           # request.user in the templates
        self.assertContains(response, "Log out")

        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)   # require_POST
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("main:home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_password(self):
        self.make_user("sara")
        response = self.client.post(reverse("accounts:login"), {"username": "sara", "password": "nope"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].non_field_errors())

    def test_login_required_pages_redirect_to_login(self):
        for name in ["accounts:profile", "accounts:edit_profile", "accounts:favorites", "accounts:bookmarks",
                     "accounts:my_reviews"]:
            url = reverse(name)
            self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")


class ProfileTests(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.make_user("sara")
        self.client.force_login(self.user)

    def test_update_profile_with_photo(self):
        response = self.client.post(reverse("accounts:edit_profile"), {
            "first_name": "Sara", "last_name": "Alharbi", "email": "sara.h@example.com",
            "bio": "I love sci-fi.", "phone": "+966 55 123 4567", "favorite_category": "scifi",
            "avatar": image("me.gif")})
        self.assertRedirects(response, reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.last_name, "Alharbi")
        self.assertEqual(self.user.profile.phone, "0551234567")
        self.assertTrue(self.user.profile.avatar.name.startswith("profiles/"))

    def test_profile_form_validation(self):
        form = ProfileForm(data={"phone": "12345", "bio": "", "favorite_category": ""}, instance=self.user.profile)
        self.assertFalse(form.is_valid())
        self.assertIn("phone", form.errors)

    def test_profile_page_shows_review_aggregates(self):
        from movies.models import Review
        a, b = self.make_movie("A"), self.make_movie("B")
        Review.objects.create(movie=a, user=self.user, score=3, text="Good movie, nice music.")
        Review.objects.create(movie=b, user=self.user, score=5, text="Excellent from start to end.")
        stats = self.client.get(reverse("accounts:profile")).context["review_stats"]
        self.assertEqual(stats, {"total": 2, "average": 4.0, "highest": 5})


class FavoritesAndBookmarksTests(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.make_user("sara")
        self.movie = self.make_movie()

    def test_toggle_favorite_needs_login_and_post(self):
        url = reverse("accounts:toggle_favorite", args=[self.movie.id])
        self.assertRedirects(self.client.post(url), f"{reverse('accounts:login')}?next={url}")
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_add_and_remove_favorite(self):
        self.client.force_login(self.user)
        url = reverse("accounts:toggle_favorite", args=[self.movie.id])
        self.client.post(url)
        self.assertIn(self.movie, self.user.profile.favorites.all())       # ManyToMany
        self.assertEqual(self.movie.favorited_by.count(), 1)
        self.client.post(url)
        self.assertNotIn(self.movie, self.user.profile.favorites.all())

    def test_add_and_remove_bookmark(self):
        self.client.force_login(self.user)
        url = reverse("accounts:toggle_bookmark", args=[self.movie.id])
        self.client.post(url)
        self.assertTrue(Bookmark.objects.filter(user=self.user, movie=self.movie).exists())
        self.client.post(url)
        self.assertFalse(Bookmark.objects.filter(user=self.user, movie=self.movie).exists())

    def test_next_must_be_on_this_site(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("accounts:toggle_bookmark", args=[self.movie.id]),
                                    {"next": "https://evil.example.com/"})
        self.assertRedirects(response, reverse("movies:detail", args=[self.movie.id]))

    def test_favorites_page_has_6_a_page(self):
        self.client.force_login(self.user)
        for n in range(8):
            self.user.profile.favorites.add(self.make_movie(f"Movie {n}"))
        page1 = self.client.get(reverse("accounts:favorites")).context["page_obj"]
        page2 = self.client.get(reverse("accounts:favorites") + "?page=2").context["page_obj"]
        self.assertEqual((len(page1), len(page2), page1.paginator.count), (6, 2, 8))


class RolesTests(SiteTestCase):
    def test_groups_are_made_with_their_permissions(self):
        from django.contrib.auth.models import Group
        editors = Group.objects.get(name="Editors")
        moderators = Group.objects.get(name="Moderators")
        self.assertTrue(editors.permissions.filter(codename="add_movie").exists())
        self.assertFalse(editors.permissions.filter(codename="delete_review").exists())
        self.assertTrue(moderators.permissions.filter(codename="delete_review").exists())
        self.assertFalse(moderators.permissions.filter(codename="add_movie").exists())

    def test_editors_and_moderators_have_exactly_their_permissions(self):
        from django.contrib.auth.models import Group
        editors = {f"{p.content_type.app_label}.{p.codename}" for p in Group.objects.get(name="Editors").permissions.all()}
        self.assertEqual(editors, {f"{app}.{action}_{model}" for app, model in
                                   [("movies", "movie"), ("movies", "movieimage"), ("actors", "actor")]
                                   for action in ("view", "add", "change", "delete")})
        moderators = {p.codename for p in Group.objects.get(name="Moderators").permissions.all()}
        self.assertEqual(moderators, {"view_review", "delete_review"})

    def test_a_moderator_deletes_reviews_but_cannot_edit_them(self):
        from movies.models import Review
        review = Review.objects.create(movie=self.make_movie(), user=self.make_user("sara"), score=2,
                                       text="Not my kind of movie at all.")
        self.client.force_login(self.make_user("mo", group="Moderators"))
        self.assertEqual(self.client.get(reverse("movies:review_edit", args=[review.id])).status_code, 403)
        self.client.post(reverse("movies:review_delete", args=[review.id]))
        self.assertFalse(Review.objects.filter(id=review.id).exists())

    def test_has_perm_follows_the_group(self):
        editor = self.make_user("ed", group="Editors")
        moderator = self.make_user("mo", group="Moderators")
        self.assertTrue(editor.has_perm("movies.change_movie"))
        self.assertTrue(editor.has_perm("actors.delete_actor"))
        self.assertFalse(editor.has_perm("movies.delete_review"))
        self.assertFalse(editor.has_perm("food.add_menuitem"))
        self.assertFalse(editor.has_perm("bookings.view_booking"))
        self.assertTrue(moderator.has_perm("movies.delete_review"))
        self.assertFalse(moderator.has_perm("food.add_menuitem"))


class TeamPageTests(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.boss = self.make_user("boss", is_staff=True, is_superuser=True)
        self.sara = self.make_user("sara")

    def test_only_user_managers_open_it(self):
        self.client.force_login(self.sara)
        self.assertEqual(self.client.get(reverse("accounts:team")).status_code, 403)
        self.client.force_login(self.boss)
        response = self.client.get(reverse("accounts:team"))
        self.assertContains(response, "sara")

    def test_promote_to_employee_and_give_permissions(self):
        from django.contrib.auth.models import Group, Permission
        self.client.force_login(self.boss)
        self.client.post(reverse("accounts:toggle_staff", args=[self.sara.id]))
        self.sara.refresh_from_db()
        self.assertTrue(self.sara.is_staff)
        perms = Permission.objects.filter(codename__in=["add_movie", "view_booking"])
        moderators = Group.objects.get(name="Moderators")
        self.client.post(reverse("accounts:team_member", args=[self.sara.id]), {
            "is_active": "on", "is_staff": "on", "groups": [moderators.id], "user_permissions": [p.id for p in perms]})
        sara = User.objects.get(id=self.sara.id)                     # fresh: the permission cache is empty
        self.assertTrue(sara.has_perm("movies.add_movie"))
        self.assertTrue(sara.has_perm("bookings.view_booking"))
        self.assertTrue(sara.has_perm("movies.delete_review"))       # from the Moderators group

    def test_cannot_lock_yourself_out(self):
        self.client.force_login(self.boss)
        self.client.post(reverse("accounts:team_member", args=[self.boss.id]), {"is_active": "", "is_staff": ""})
        self.boss.refresh_from_db()
        self.assertTrue(self.boss.is_active and self.boss.is_staff)
        self.client.post(reverse("accounts:toggle_staff", args=[self.boss.id]))
        self.boss.refresh_from_db()
        self.assertTrue(self.boss.is_staff)

    def test_staff_manager_cannot_change_a_superuser(self):
        from django.contrib.auth.models import Permission
        manager = self.make_user("manager", is_staff=True)
        manager.user_permissions.add(Permission.objects.get(codename="change_user"))
        self.client.force_login(manager)
        self.client.post(reverse("accounts:toggle_staff", args=[self.boss.id]))
        self.boss.refresh_from_db()
        self.assertTrue(self.boss.is_staff)

    def test_user_manager_cannot_open_the_permissions_page_or_give_himself_permissions(self):
        from django.contrib.auth.models import Permission
        manager = self.make_user("manager2", is_staff=True)
        manager.user_permissions.add(Permission.objects.get(codename="change_user"))
        self.client.force_login(manager)
        self.assertEqual(self.client.get(reverse("accounts:team")).status_code, 403)
        self.client.post(reverse("accounts:team_member", args=[manager.id]),
                         {"is_active": "on", "is_staff": "on",
                          "user_permissions": [Permission.objects.get(codename="delete_movie").id]})
        manager = get_user_model().objects.get(id=manager.id)
        self.assertFalse(manager.has_perm("movies.delete_movie"))

    def test_nobody_edits_their_own_access_and_user_permissions_are_not_offered(self):
        self.client.force_login(self.boss)
        self.assertRedirects(self.client.get(reverse("accounts:team_member", args=[self.boss.id])),
                             reverse("accounts:team"))
        page = self.client.get(reverse("accounts:team_member", args=[self.sara.id]))
        self.assertNotContains(page, "Can change user")
