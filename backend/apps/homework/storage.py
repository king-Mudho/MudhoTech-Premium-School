"""Store submitted work outside the publicly served media directory."""
import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateHomeworkStorage(FileSystemStorage):
    @property
    def base_location(self):
        return str(settings.PRIVATE_HOMEWORK_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise ValueError("Submitted files are only available through the authorised download endpoint.")
