from rest_framework import serializers

from engine.graph import Graph, GraphError, validate as validate_graph

from .crypto import decrypt_url, mask_url
from .models import Run, Workflow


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


class RunSerializer(serializers.ModelSerializer):
    """Read view of a run. Runs are created via the workflow `runs` action, so
    every field is read-only here. source_ref is decrypted then masked, so an
    rtsp password never leaves the server."""
    source_ref = serializers.SerializerMethodField()

    class Meta:
        model = Run
        fields = ["id", "workflow", "status", "source_kind", "source_ref",
                  "params", "frames", "dropped", "records_count", "error",
                  "created_at", "started_at", "finished_at"]
        read_only_fields = fields

    def get_source_ref(self, obj):
        return mask_url(decrypt_url(obj.source_ref))
