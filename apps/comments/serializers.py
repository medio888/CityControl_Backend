from rest_framework import serializers

from apps.comments.models import Comment


class CommentSerializer(serializers.ModelSerializer):
    author_email = serializers.EmailField(
        source="author.email",
        read_only=True,
    )
    author_role = serializers.CharField(
        source="author.role",
        read_only=True,
    )

    class Meta:
        model = Comment
        fields = [
            "id",
            "report",
            "author",
            "author_email",
            "author_role",
            "body",
            "is_internal",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "author",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        if (
            self.instance is not None
            and "is_internal" in self.initial_data
        ):
            raise serializers.ValidationError(
                {
                    "is_internal": (
                        "Comment visibility cannot be changed after creation."
                    )
                }
            )

        return attrs
