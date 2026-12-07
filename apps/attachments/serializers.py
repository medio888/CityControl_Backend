import os
from PIL import Image
from django.conf import settings
from rest_framework import serializers

from apps.attachments.models import Attachment


class AttachmentSerializer(serializers.ModelSerializer):
    uploaded_by_email = serializers.EmailField(source="uploaded_by.email", read_only=True)

    class Meta:
        model = Attachment
        fields = [
            "id",
            "report",
            "uploaded_by",
            "uploaded_by_email",
            "file",
            "original_name",
            "content_type",
            "size_bytes",
            "is_internal",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "uploaded_by",
            "original_name",
            "content_type",
            "size_bytes",
            "created_at",
        ]

    def validate_file(self, uploaded_file):
        max_size = getattr(settings, "MAX_ATTACHMENT_SIZE_BYTES", 10 * 1024 * 1024)
        allowed_exts = getattr(
            settings,
            "ALLOWED_ATTACHMENT_EXTENSIONS",
            {".jpg", ".jpeg", ".png", ".webp", ".pdf"},
        )

        if uploaded_file.size > max_size:
            raise serializers.ValidationError("File size exceeds the maximum allowed limit (10 MB).")

        ext = os.path.splitext(uploaded_file.name)[1].lower()
        if ext not in allowed_exts:
            raise serializers.ValidationError(f"Unsupported file extension: {ext}.")

        if ext in {".jpg", ".jpeg", ".png", ".webp"}:
            try:
                img = Image.open(uploaded_file)
                img.verify()
                uploaded_file.seek(0)
            except Exception:
                raise serializers.ValidationError("Uploaded file is not a valid image.")
        elif ext == ".pdf":
            header = uploaded_file.read(5)
            uploaded_file.seek(0)
            if header != b"%PDF-":
                raise serializers.ValidationError("Uploaded file is not a valid PDF document.")

        return uploaded_file
