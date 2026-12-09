"""Django REST Framework serializers for AI recommendations and ticket APIs."""

from rest_framework import serializers

from tickets.models import Ticket


class SmartRecommendationRequestSerializer(serializers.Serializer):
    problem_text = serializers.CharField(min_length=3, max_length=2500, trim_whitespace=True)


class TicketSummarySerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.display_name", read_only=True)
    assigned_agent_name = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "ticket_number",
            "title",
            "category_name",
            "priority",
            "ai_suggested_priority",
            "status",
            "created_by_name",
            "assigned_agent_name",
            "created_at",
            "updated_at",
        ]

    def get_assigned_agent_name(self, obj):
        return obj.assigned_agent.display_name if obj.assigned_agent else "Unassigned"
