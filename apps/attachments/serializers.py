import os

from django.conf import settings
from django.urls import reverse
from PIL import Image, UnidentifiedImageError
from rest_framework import serializers

from apps.attachments.models import Attachment


class AttachmentSerializer(serializers.ModelSerializer):
    uploaded_by_email = serializers.EmailField(
        source="uploaded_by.email",
        read_only=True,
    )
    file = serializers.FileField(write_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Attachment
        fields = [
            "id",
            "report",
            "uploaded_by",
            "uploaded_by_email",
            "file",
            "download_url",
            "original_name",
            "content_type",
            "size_bytes",
            "is_internal",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "uploaded_by",
            "uploaded_by_email",
            "download_url",
            "original_name",
            "content_type",
            "size_bytes",
            "created_at",
        ]

    def get_download_url(self, obj):
        request = self.context.get("request")

        url = reverse(
            "attachment-download",
            kwargs={"pk": obj.pk},
        )

        if request is not None:
            return request.build_absolute_uri(url)

        return url

    def validate_file(self, uploaded_file):
        max_size = getattr(
            settings,
            "MAX_ATTACHMENT_SIZE_BYTES",
            10 * 1024 * 1024,
        )
        allowed_exts = getattr(
            settings,
            "ALLOWED_ATTACHMENT_EXTENSIONS",
            {".jpg", ".jpeg", ".png", ".webp", ".pdf"},
        )

        if uploaded_file.size > max_size:
            raise serializers.ValidationError(
                "File size exceeds the maximum allowed limit."
            )

        ext = os.path.splitext(uploaded_file.name)[1].lower()

        if ext not in allowed_exts:
            raise serializers.ValidationError(
                f"Unsupported file extension: {ext}."
            )

        if ext in {".jpg", ".jpeg", ".png", ".webp"}:
            expected_formats = {
                ".jpg": "JPEG",
                ".jpeg": "JPEG",
                ".png": "PNG",
                ".webp": "WEBP",
            }

            try:
                with Image.open(uploaded_file) as image:
                    detected_format = image.format
                    image.verify()

                if detected_format != expected_formats[ext]:
                    raise serializers.ValidationError(
                        "Image content does not match its extension."
                    )

            except (
                UnidentifiedImageError,
                OSError,
                ValueError,
                Image.DecompressionBombError,
            ) as exc:
                raise serializers.ValidationError(
                    "Uploaded file is not a valid image."
                ) from exc
            finally:
                uploaded_file.seek(0)

        elif ext == ".pdf":
            header = uploaded_file.read(5)
            uploaded_file.seek(0)

            if header != b"%PDF-":
                raise serializers.ValidationError(
                    "Uploaded file is not a valid PDF document."
                )

        return uploaded_file

    def create(self, validated_data):
        uploaded_file = validated_data["file"]
        extension = os.path.splitext(uploaded_file.name)[1].lower()

        content_types = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".pdf": "application/pdf",
        }

        validated_data["original_name"] = uploaded_file.name
        validated_data["content_type"] = content_types[extension]
        validated_data["size_bytes"] = uploaded_file.size

        return super().create(validated_data)
