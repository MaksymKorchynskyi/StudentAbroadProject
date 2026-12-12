from rest_framework import serializers

from .models import Program


class ProgramSerializer(serializers.ModelSerializer):
    """Public, read-only representation of a published program.

    Personal data of the person who submitted the program (name, email)
    and internal moderation notes are deliberately not exposed.
    """

    university = serializers.StringRelatedField(read_only=True)
    home_university = serializers.PrimaryKeyRelatedField(read_only=True)
    useful_links = serializers.SerializerMethodField()

    class Meta:
        model = Program
        fields = [
            "id", "slug", "name_uk", "name_en",
            "university", "home_university",
            "program_type", "study_level",
            "faculty_uk", "faculty_en",
            "description_uk", "description_en",
            "testimonial_uk", "testimonial_en",
            "useful_links", "created_at",
        ]
        read_only_fields = fields

    def get_useful_links(self, obj):
        return obj.get_useful_links_combined()
