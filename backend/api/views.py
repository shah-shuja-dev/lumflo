import json
from pathlib import Path

from django.conf import settings
from rest_framework import status, views, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from engine.graph import Graph, GraphError, validate as validate_graph

from .models import Workflow
from .serializers import WorkflowSerializer

# repo-root models/ dir (settings.BASE_DIR is backend/)
MODELS_DIR = Path(settings.BASE_DIR).parent / "models"


class WorkflowViewSet(viewsets.ModelViewSet):
    """CRUD for saved workflows, plus /validate and /{id}/export."""
    queryset = Workflow.objects.all()
    serializer_class = WorkflowSerializer

    @action(detail=False, methods=["post"])
    def validate(self, request):
        graph = request.data.get("graph", request.data)
        try:
            validate_graph(Graph.from_dict(graph))
        except (GraphError, ValueError, TypeError, KeyError) as e:
            return Response({"valid": False, "error": str(e)},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response({"valid": True})

    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        return Response(self.get_object().graph)


class ModelsList(views.APIView):
    """List model-registry metadata from models/*/manifest.json.

    Reads manifests directly (no onnxruntime import) so the web process stays
    light; weights presence is reported but not loaded.
    """

    def get(self, request):
        out = []
        for mdir in sorted(p for p in MODELS_DIR.glob("*") if p.is_dir()):
            mf = mdir / "manifest.json"
            if not mf.exists():
                continue
            d = json.loads(mf.read_text(encoding="utf-8"))
            labels = d.get("labels")
            if labels is None:
                lf = mdir / "labels.txt"
                labels = (lf.read_text(encoding="utf-8").splitlines()
                          if lf.exists() else [])
            weights = d.get("weights", f"{d.get('id', mdir.name)}.onnx")
            out.append({
                "id": d.get("id", mdir.name),
                "task": d.get("task"),
                "input_size": d.get("input", {}).get("size"),
                "num_classes": len([x for x in labels if x]),
                "sample_classes": [x for x in labels if x][:8],
                "license": d.get("license", ""),
                "has_weights": (mdir / weights).exists(),
            })
        return Response(out)
