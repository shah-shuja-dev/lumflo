from django.urls import re_path

from . import consumers

websocket_urlpatterns = [
    re_path(r"^ws/runs/(?P<run_id>\d+)/$", consumers.RunEventsConsumer.as_asgi()),
    re_path(r"^ws/webcam/(?P<run_id>\d+)/$",
            consumers.WebcamIngestConsumer.as_asgi()),
]
