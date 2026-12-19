"""Branch accounts: every branch (Cinema) has its own login that sees only that branch.

A BranchStaff row links a user to ONE branch (OneToOne: an account belongs to one branch; a branch can have several
accounts, e.g. the manager and the assistant manager). The account is not staff and has no global permissions:
what it may see and change is decided by this link alone (branches/access.py).
"""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from bookings.models import Cinema


class BranchStaff(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="branch_staff")
    cinema = models.ForeignKey(Cinema, on_delete=models.CASCADE, related_name="staff")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["cinema__name", "user__username"]
        verbose_name = _("branch account")
        verbose_name_plural = _("branch accounts")

    def __str__(self) -> str:
        return f"{self.user.username} -> {self.cinema.name}"
