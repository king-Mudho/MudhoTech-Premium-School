"""Admission documents are not served from the public media directory."""
from django.conf import settings
from django.core.files.storage import FileSystemStorage
import os


class PrivateAdmissionStorage(FileSystemStorage):
    @property
    def base_location(self):
        return str(settings.PRIVATE_ADMISSION_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise ValueError("Admission documents require an authorised download.")
