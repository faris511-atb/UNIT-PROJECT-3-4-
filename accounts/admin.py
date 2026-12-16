from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from accounts.models import Bookmark, Profile

User = get_user_model()


class ProfileInline(admin.StackedInline):
    """The profile is edited on the user's page in the Admin (OneToOne)."""
    model = Profile
    can_delete = False
    filter_horizontal = ["favorites"]
    extra = 0


class BookmarkInline(admin.TabularInline):
    model = Bookmark
    extra = 0
    autocomplete_fields = ["movie"]


admin.site.unregister(User)


@admin.register(User)
class SiteUserAdmin(UserAdmin):
    inlines = [ProfileInline, BookmarkInline]
    list_display = ["username", "email", "first_name", "last_name", "groups_list", "is_staff", "is_active"]
    list_filter = ["groups", "is_staff", "is_superuser", "is_active"]

    @admin.display(description="Groups")
    def groups_list(self, user):
        return ", ".join(group.name for group in user.groups.all()) or "-"


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ["user", "phone", "favorite_category", "created_at"]
    list_filter = ["favorite_category"]
    search_fields = ["user__username", "user__email", "phone"]
    filter_horizontal = ["favorites"]


@admin.register(Bookmark)
class BookmarkAdmin(admin.ModelAdmin):
    list_display = ["user", "movie", "created_at"]
    list_filter = ["movie"]
    search_fields = ["user__username", "movie__title"]


admin.site.site_header = "ClassicCinema Admin"
admin.site.site_title = "ClassicCinema Admin"
admin.site.index_title = "Manage the cinema"
