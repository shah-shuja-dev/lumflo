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
