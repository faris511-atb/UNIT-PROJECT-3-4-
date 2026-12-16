from django import forms
from django.utils.translation import gettext_lazy as _

IMAGE_MAX_MB = 5


def check_image_size(image):
    """Stop images bigger than IMAGE_MAX_MB. Only a new upload has content_type
    (on the edit pages, no new file = the old image, which is fine)."""
    if image and hasattr(image, "content_type") and image.size > IMAGE_MAX_MB * 1024 * 1024:
        raise forms.ValidationError(_("The image is too big (max %(mb)s MB).") % {"mb": IMAGE_MAX_MB})
    return image
