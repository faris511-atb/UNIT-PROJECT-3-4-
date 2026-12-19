from django.contrib import admin

from branches.models import BranchStaff


@admin.register(BranchStaff)
class BranchStaffAdmin(admin.ModelAdmin):
    list_display = ["user", "cinema", "created_at"]
    list_filter = ["cinema"]
    search_fields = ["user__username", "user__email", "cinema__name"]
    autocomplete_fields = ["user"]
