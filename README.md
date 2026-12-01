# Echo Review

Echo Review uses the authors’ pretrained SimpsonEF checkpoints to trace the left ventricle and estimate ejection fraction from an apical four-chamber video. The studio displays the source video, overlay, and image-space volume curve. See [the method and benchmark results](docs/SIMPSONEF_EXPLAINED.md).

## Project folders

- [`app/`](app/) contains the inference server and browser interface.
- [`docs/`](docs/) contains the SimpsonEF explanation, benchmark results, and the [LLM project handoff](docs/LLM_PROJECT_HANDOFF.md).
- [`Constraint Notebook/`](<Constraint Notebook/>) contains the original training notebook.
- [`data/EchoNet-Dynamic/`](data/EchoNet-Dynamic/) contains the original AVI under `Videos/`, plus `FileList.csv` and `VolumeTracings.csv`.
- [`data/inference/`](data/inference/) contains the saved comparison MP4. `.runtime/` holds the installed dependencies and released checkpoints.

## Run SimpsonEF on Windows

Run this from the project folder. The three checkpoints are already installed in the local SimpsonEF checkout.

```powershell
python app/demo_server.py --port 8766
```

If your terminal selects a Python environment without PyTorch, use the Python 3.12 installation verified on this machine:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" .\app\demo_server.py --port 8766
```

Open [http://127.0.0.1:8766](http://127.0.0.1:8766).

1. Click **Choose Video** and select an original `.avi` from [`data/EchoNet-Dynamic/Videos/`](data/EchoNet-Dynamic/Videos/).
2. Click **Run Inference**. Once it finishes, click **Play** or scrub through the synchronized **Original** and **Overlay** views. Green identifies end-diastole and orange identifies end-systole. The ejection fraction estimate and volume curve appear beneath the clip.
3. For a private accuracy check, choose a clip listed as `TEST` in `data/EchoNet-Dynamic/FileList.csv` and compare the displayed EF with that clip’s `EF` column.

The studio starts with an empty playback panel. Uploads run on the local machine. Start with a few seconds of footage. The CPU runner accepts up to 600 frames and 50 MB per clip.

### Set up on another machine

```powershell
$revision = 'b78e18dc0371458f59a6b3df7089c60c7e797cbf'
New-Item -ItemType Directory -Force .runtime | Out-Null
curl.exe -fL "https://codeload.github.com/gowthamaanp/simpsonef/zip/$revision" -o .runtime/simpsonef.zip
Expand-Archive -LiteralPath .runtime/simpsonef.zip -DestinationPath .runtime
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install --target .runtime/cpu "opencv-python-headless>=4.10,<5" scipy imageio-ffmpeg
```

## Preview on Windows

From the project folder, run:

```powershell
python app/demo_server.py --preview --port 8767
```

Open [http://127.0.0.1:8767](http://127.0.0.1:8767) to see the empty workspace. Use the SimpsonEF launch command above to run inference.

The interface adapts the thin borders and compact controls from the Linear reference in [Awesome Design MD](https://github.com/VoltAgent/awesome-design-md). It uses a black workspace and a teal volume trace.

## Recover a disconnected Colab run

Keep the existing Drive project. Section 0 creates its folder structure before it trains, so the presence of folders alone cannot establish how far the run got. Reconnect with a GPU runtime, run Section 0 with the same `PROJECT_NAME`, `SYNTHETIC` setting, and configuration, and leave `FORCE_RERUN = False`. Section 0.6 reports saved progress. This notebook expects the directories `checkpoints`, `data/manifests`, `experiments`, and `outputs` under the printed `PROJECT` path.

```python
print("Project:", PROJECT)
print("Raw AVIs:", sum(1 for _ in (RAW / "Videos").glob("*.avi")))
progress_dashboard()
for path in sorted((PROJECT / "checkpoints").rglob("*.pt")):
    print(path.relative_to(PROJECT))
```

- If the manifest is missing or invalid, rerun Section 1. Keep `data/raw` and `data/processed`. Section 1 can use the saved archive or extracted videos and reuse valid per-video preprocessing records.
- If a checkpoint exists, rerun the matching incomplete training stage with the same settings. Sections 6, 7, 9, 11, and 12 cover smoke training, segmentation experiments, full segmentation, EF experiments, and full EF respectively. Training resumes at the last committed epoch and repeats the interrupted epoch. If there is no committed checkpoint for that run, that run starts at epoch one.
- If there was a Python error, keep the complete traceback, failing cell number, and last status from Section 0.6. A disconnect alone does not identify which operation failed.

## Run with the trained models in Colab

1. Run Section 0 of [`Constraint Notebook/EchoVision_AI_Master.ipynb`](<Constraint Notebook/EchoVision_AI_Master.ipynb>) to mount Drive and restore the project's Python modules. Finish both full-model runs and run Section 17.1 to export the checkpoints. Keep the two checkpoint paths printed by that cell.
2. Put `app/demo_server.py` and the entire `app/studio` folder together in a Drive folder, such as `MyDrive/EchoVisionStudio`.
3. Paste this into a new cell. Set the folder and both checkpoint paths, then run it in the same runtime:

```python
import sys
from pathlib import Path
from google.colab import output

studio_dir = Path("/content/drive/MyDrive/EchoVisionStudio")
sys.path.insert(0, str(studio_dir))
from demo_server import model_runner, start_studio

seg_weights = PROJECT / "outputs/models/seg-PASTE_EXPORTED_ID.pt"
ef_weights = PROJECT / "outputs/models/ef-PASTE_EXPORTED_ID.pt"
runner = model_runner(PROJECT / "source", seg_weights, ef_weights)
if "studio_server" in globals():
    studio_server.shutdown()
    studio_server.server_close()
studio_server = start_studio(runner, port=0)
output.serve_kernel_port_as_iframe(studio_server.server_port, height=850)
```

Choose a clip, select **Run inference**, and wait for the comparison. The notebook handles its own decoding, preprocessing, and model loading. Prefer a short clip for the demo. The runtime must stay connected while the app is in use.

To run trained inference locally, copy the notebook-generated `PROJECT/source` folder and both exports to your machine and install the dependencies listed in notebook Section 0. Launch the studio with:

```powershell
python app/demo_server.py --source "path/to/source" --seg "path/to/seg-export.pt" --ef "path/to/ef-export.pt"
```

## Record for LinkedIn

1. Use a clip you have permission to publish. Run inference before recording so the result is ready. [Stanford dataset agreement](https://echonet.github.io/dynamic/#access)
2. Use your system screen recorder to capture the browser window. Play the synchronized views and scrub to a point where the overlay and volume curve change.
