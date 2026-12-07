from rest_framework import serializers

from engine.graph import Graph, GraphError, validate as validate_graph

from .models import Workflow


class WorkflowSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workflow
        fields = ["id", "name", "graph", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_graph(self, value):
        """Reject a workflow whose graph fails engine validation."""
        try:
            validate_graph(Graph.from_dict(value))
        except (GraphError, ValueError, TypeError, KeyError) as e:
            raise serializers.ValidationError(str(e))
        return value
