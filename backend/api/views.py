import json
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse
from rest_framework import status, views, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from engine.export import export as export_records
from engine.graph import (CATALOGUE, PORT_COLORS, Graph, GraphError,
                          validate as validate_graph)

from .crypto import encrypt_url
from .models import Run, Workflow
from .serializers import RunSerializer, WorkflowSerializer

_CTYPE = {"json": "application/json", "csv": "text/csv", "txt": "text/plain"}


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip()]

# repo-root models/ dir (settings.BASE_DIR is backend/)
MODELS_DIR = Path(settings.BASE_DIR).parent / "models"


def _start_inprocess(run_id):
    """When no separate worker/Redis is configured (settings.INPROCESS_RUNS),
    execute the run in a daemon thread in this process. The in-memory channel
    layer then reaches the RunEventsConsumer in the same process, so a single
    local `runserver` streams live events with no broker."""
    if not settings.INPROCESS_RUNS:
        return
    import threading

    from .runner import execute_run
    threading.Thread(target=execute_run, args=(run_id,),
                     name=f"lumflo-run-{run_id}", daemon=True).start()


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

    @action(detail=True, methods=["get", "post"])
    def runs(self, request, pk=None):
        """GET lists this workflow's runs; POST queues a new one. An rtsp
        source url is encrypted at rest; file paths stay as given."""
        wf = self.get_object()
        if request.method == "GET":
            return Response(RunSerializer(wf.runs.all(), many=True).data)
        kind = request.data.get("source_kind", "")
        ref = request.data.get("source", "") or ""
        if kind == "rtsp":
            ref = encrypt_url(ref)
        run = Run.objects.create(
            workflow=wf, source_kind=kind, source_ref=ref,
            params=request.data.get("params", {}) or {})
        _start_inprocess(run.id)
        return Response(RunSerializer(run).data, status=status.HTTP_201_CREATED)


class RunViewSet(viewsets.ReadOnlyModelViewSet):
    """Read a run's status/counts, stop it, or download its records."""
    queryset = Run.objects.all()
    serializer_class = RunSerializer

    @action(detail=True, methods=["post"])
    def stop(self, request, pk=None):
        run = self.get_object()
        if run.status in (Run.QUEUED, Run.RUNNING):
            run.status = Run.STOPPING
            run.save(update_fields=["status"])
        return Response(RunSerializer(run).data)

    @action(detail=True, methods=["get"])
    def results(self, request, pk=None):
        run = self.get_object()
        fmt = request.query_params.get("format", "json").lower()
        if fmt not in _CTYPE:
            return Response({"error": f"unknown format {fmt!r} (json|csv|txt)"},
                            status=status.HTTP_400_BAD_REQUEST)
        text = export_records(_read_jsonl(run.jsonl_path), fmt)
        return HttpResponse(text, content_type=_CTYPE[fmt])


class NodeCatalogue(views.APIView):
    """Expose the engine node catalogue (plan.md section 5.2) so the editor's
    node palette and drag-time type check read the same ports and types the
    server-side validator enforces. Static data; cache client-side."""

    def get(self, request):
        nodes = [{
            "type": spec.type,
            "inputs": spec.inputs,
            "outputs": spec.outputs,
            "required_params": list(spec.required_params),
            "required_inputs": list(spec.required_inputs),
            "is_source": spec.is_source,
            "passthrough": list(spec.passthrough),
        } for spec in CATALOGUE.values()]
        return Response({"nodes": nodes, "port_colors": PORT_COLORS})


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
