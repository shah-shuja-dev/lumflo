"""WebSocket consumers (plan s7).

RunEventsConsumer  (/ws/runs/{id}/)   relays the worker's frame/overlay/stats/
                                      record/done events to the browser.
WebcamIngestConsumer (/ws/webcam/{id}/) receives binary JPEG frames from the
                                      browser and forwards them to the worker's
                                      private frame channel for that run.

Sync consumers: they run in a thread, so direct ORM access is fine.
"""
from __future__ import annotations

import base64

from asgiref.sync import async_to_sync
from channels.generic.websocket import JsonWebsocketConsumer, WebsocketConsumer

from api.models import Run
from api.runner import group_name


class RunEventsConsumer(JsonWebsocketConsumer):
    def connect(self):
        self.run_id = int(self.scope["url_route"]["kwargs"]["run_id"])
        self.group = group_name(self.run_id)
        async_to_sync(self.channel_layer.group_add)(self.group, self.channel_name)
        self.accept()

    def disconnect(self, code):
        if hasattr(self, "group"):
            async_to_sync(self.channel_layer.group_discard)(
                self.group, self.channel_name)

    def run_event(self, message):               # dispatched by group_send type
        self.send_json({"event": message["event"], "data": message["data"]})


class WebcamIngestConsumer(WebsocketConsumer):
    def connect(self):
        self.run_id = int(self.scope["url_route"]["kwargs"]["run_id"])
        self.accept()

    def _frame_channel(self):
        try:
            return Run.objects.get(pk=self.run_id).params.get("frame_channel")
        except Run.DoesNotExist:
            return None

    def receive(self, text_data=None, bytes_data=None):
        ch = self._frame_channel()
        if ch and bytes_data:
            async_to_sync(self.channel_layer.send)(
                ch, {"jpeg": base64.b64encode(bytes_data).decode()})

    def disconnect(self, code):
        ch = self._frame_channel()
        if ch:
            async_to_sync(self.channel_layer.send)(ch, {"eof": True})
