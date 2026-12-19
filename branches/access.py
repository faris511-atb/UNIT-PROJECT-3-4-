"""Who may open a branch's pages: the superuser (every branch) and the branch's own accounts (their branch only)."""

from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from bookings.models import Cinema


def branch_of(user):
    """The branch (Cinema) this account belongs to, or None. Cached on the user for the request."""
    if not user.is_authenticated:
        return None
    if not hasattr(user, "_branch_cache"):
        link = getattr(user, "branch_staff", None)   # RelatedObjectDoesNotExist is an AttributeError
        user._branch_cache = link.cinema if link else None
    return user._branch_cache


def can_manage_branch(user, cinema) -> bool:
    if not user.is_authenticated or cinema is None:
        return False
    if user.is_superuser:
        return True
    branch = branch_of(user)
    return branch is not None and branch.id == cinema.id


def get_branch_or_403(request, cinema_id: int) -> Cinema:
    cinema = get_object_or_404(Cinema, id=cinema_id)
    if not can_manage_branch(request.user, cinema):
        raise PermissionDenied
    return cinema


def require_superuser(request) -> None:
    if not (request.user.is_authenticated and request.user.is_superuser):
        raise PermissionDenied
