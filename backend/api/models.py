from pathlib import Path

from django.conf import settings
from django.db import models


class Workflow(models.Model):
    """A saved workflow graph (the section-5 JSON) with timestamps."""
    name = models.CharField(max_length=200)
    graph = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.name} (#{self.pk})"


class Run(models.Model):
    """One execution of a workflow. The worker picks up QUEUED runs, streams
    records to a per-run JSONL file, and updates counts/status here. Stop is
    cooperative: the API sets STOPPING, the executor reads it each frame."""
    QUEUED, RUNNING, STOPPING, DONE, STOPPED, ERROR = (
        "queued", "running", "stopping", "done", "stopped", "error")
    STATUSES = [QUEUED, RUNNING, STOPPING, DONE, STOPPED, ERROR]
    LIVE = {QUEUED, RUNNING, STOPPING}

    workflow = models.ForeignKey(
        Workflow, on_delete=models.CASCADE, related_name="runs")
    status = models.CharField(max_length=12, default=QUEUED)
    source_kind = models.CharField(max_length=20, blank=True)  # file/rtsp/webcam
    source_ref = models.TextField(blank=True)   # path, or encrypted rtsp url
    params = models.JSONField(default=dict)      # fps, max_frames, threads, ...
    frames = models.IntegerField(default=0)
    dropped = models.IntegerField(default=0)
    records_count = models.IntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"run #{self.pk} of {self.workflow_id} [{self.status}]"

    @property
    def jsonl_path(self) -> Path:
        return Path(settings.RUNS_DIR) / f"run_{self.pk}.jsonl"
