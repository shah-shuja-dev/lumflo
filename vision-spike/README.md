# CPU vision spike

Measures detect -> crop -> classify on your laptop (no GPU) so we pick models from real numbers.

## Run (Windows, PowerShell or WSL)

```bash
python -m venv .venv
.venv\Scripts\activate        # WSL/Linux: source .venv/bin/activate
pip install -r requirements.txt
python bench.py --source 0 --frames 60        # webcam (stand in view), or
python bench.py --source path\to\video.mp4    # any clip with people
```

Close the browser and Docker first so RAM is not skewed. Keep the laptop plugged in.
Takes a few minutes; downloads about 30 MB of models into `models/`.
Then send me `spike_results.json` (or paste the printed table).
