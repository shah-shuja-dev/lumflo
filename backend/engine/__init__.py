"""LumFlo engine: typed vision-workflow graph, validator, executor, exporters.

Importable without Django or a web stack (plan.md section 14). Inference
(onnxruntime, cv2) is pulled in only by the detect/classify code paths, so the
graph, validator, expression evaluator and exporters stay dependency-light.
"""
__version__ = "0.1.0"
