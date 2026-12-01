# Echo Review project handoff

Echo Review is a local research demo for reviewing apical four-chamber echocardiogram videos. It runs the published **SimpsonEF** checkpoints by **Gowthamaan Palani and Ganapathy Krishnamurthi**. The project contribution is the local inference integration, video processing and export, and browser interface. The authors trained the checkpoints and developed the measurement method. [SimpsonEF project and paper](https://gowthamaanp.github.io/simpsonef/)

## Project layout

Paths below are relative to the project root.

| Path | Role |
| --- | --- |
| `README.md` | Setup, launch, folder map, and instructions for reopening the original Colab workflow. |
| `app/demo_server.py` | Python HTTP server and launch entry point. Serves the UI, checks model availability, validates uploads, runs one inference job at a time, and serves seekable result videos. |
| `app/simpson_studio.py` | Adapter around the authors’ SimpsonEF code. Loads the pinned release, decodes the clip, calls `SimpsonEF.analyse()`, draws the tracings, and assembles the result values. |
| `app/video_export.py` | Encodes frame sequences as H.264 MP4s with FFmpeg for browser playback. |
| `app/studio/index.html` | Page structure for upload, synchronized Original and Overlay playback, Ejection Fraction, and the LV Volume Curve. |
| `app/studio/styles.css` | Black theme, Arial typography, responsive layout, and playback controls. |
| `app/studio/app.js` | Uploads the selected video, polls the inference job, loads the comparison MP4, and synchronizes playback and the volume chart. |
| `Constraint Notebook/EchoVision_AI_Master.ipynb` | Original Colab training and exploration notebook. Its own segmentation and EF experiments form a separate workflow. |
| `docs/SIMPSONEF_EXPLAINED.md` | Detailed model explanation, benchmark references, and checkpoint attribution. |
| `data/EchoNet-Dynamic/Videos/0X1A50422240E04D03.avi` | Original dataset clip used for the local demo. |
| `data/EchoNet-Dynamic/FileList.csv` | Dataset metadata, including clip names, reference EF, and split labels. |
| `data/EchoNet-Dynamic/VolumeTracings.csv` | Expert contour points for annotated frames, useful for visual comparison or evaluation. |
| `data/inference/0X1A50422240E04D03-comparison.mp4` | Saved side-by-side result from the demo clip. New browser jobs use temporary storage. |
| `.runtime/cpu/` | Locally installed video dependencies. The Windows launch uses an interpreter with CPU PyTorch. |
| `.runtime/simpsonef-b78e18dc0371458f59a6b3df7089c60c7e797cbf/` | Pinned upstream source, checkpoints, calibration, and licences. `.gitignore` excludes local runtime and dataset files. |

## How we explored the project

1. **Started with the EchoNet-Dynamic dataset and an original notebook.** The notebook organizes the work into ingesting videos and CSVs, checking expert tracings, comparing segmentation candidates such as U-Net and ResNet18-based U-Net, testing temporal EF models, and evaluating selected models on held-out data.
2. **Preserved the Colab work.** The Colab session disconnected after dataset and project setup. The saved folder structure alone did not establish which training epochs had completed. The original notebook remains in `Constraint Notebook/` for study and possible checkpoint recovery.
3. **Tested an existing baseline.** We initially used the original EchoNet-Dynamic release to verify the local inference workflow, including upload, overlay generation, and playback. That integration used the DeepLabV3 segmentation and R(2+1)D EF checkpoints from Ouyang et al. [Original EchoNet-Dynamic paper](https://doi.org/10.1038/s41586-020-2145-8)
4. **Switched the app to SimpsonEF.** The selection was driven by interpretability. Its overlay shows the geometry used to compute EF. We pinned the authors’ release, wired it into the server, and verified the finished interface on an original EchoNet-Dynamic AVI.

## The pretrained model and how it works

The current app uses upstream revision `b78e18dc0371458f59a6b3df7089c60c7e797cbf` and runs its single-plane pipeline. The release contains three trained checkpoints totaling about **4.48 million parameters**, plus a calibration file. [Pinned source and checkpoints](https://github.com/gowthamaanp/simpsonef/tree/b78e18dc0371458f59a6b3df7089c60c7e797cbf)

| Stage | Released file | What it does |
| --- | --- | --- |
| **FrameTracer** | `checkpoints/frametracer.pt` | Uses a 13-frame temporal window to predict 42 points per frame. Two points define the ventricle’s long axis. The other 40 form the endpoints of 20 chords across the cavity. The per-frame geometry gives the volume curve. |
| **BeatFinder** | `checkpoints/beatfinder.pt` | A two-layer bidirectional GRU uses the chord widths and long-axis length over time to pair end-diastole (ED, near the end of filling) with end-systole (ES, near the end of contraction). Its auxiliary EF quantiles help calibrate the interval. |
| **BeatTracer** | `checkpoints/beattracer.pt` | Jointly refines the ED and ES tracings from the two temporal windows for each beat. The app enables the upstream 15-copy averaging over scaled and rotated inputs. |
| **EF and interval** | `src/simpson.py`, `src/pipeline.py`, `checkpoints/conformal.json` | Computes EF from each pair of refined tracings, reports the median across beats, and applies the released calibration to produce a 90% prediction interval. |

For each tracing, Simpson’s method of disks approximates the ventricle as 20 disks. If `L` is the long-axis length and `dᵢ` is the width of chord `i`, the volume estimate is `V = (π/4) × (L/20) × Σ dᵢ²`. The EF for one beat is `100 × (1 − V_ES / V_ED)`. Final EF is therefore directly tied to the ED and ES tracings. The displayed curve comes from the per-frame FrameTracer geometry and uses image-space cubic pixels. [Upstream method and training code](https://github.com/gowthamaanp/simpsonef)

## What happens when someone runs inference

1. The user selects an AVI in the browser. `app.js` sends the video to `POST /api/infer` and polls `GET /api/jobs/<id>`. The default server binds to localhost.
2. The adapter decodes the video with OpenCV, converts frames to grayscale, and pads and resizes them to 112 × 112 when needed. The upload limit is 50 MB and the SimpsonEF adapter accepts up to 600 frames.
3. The adapter calls the pretrained pipeline with the frames. The AVI is the inference input. The two CSV files are reference data for checking or evaluating the output.
4. The backend writes `original.mp4`, `segmented.mp4`, and `comparison.mp4`. The browser plays `comparison.mp4` as a single side-by-side video so both views remain synchronized. The JSON result supplies `predicted_ef`, `ef_interval`, `volume_pixels`, `beats`, and `fps` for the measurement panel and plot.

## What was verified

- **Local workflow.** The original 184-frame demo clip produced **58.8% EF**. `FileList.csv` gives a reference of **56.1%**, an absolute difference of **2.7 percentage points**. The clip is labelled `TRAIN`, so this is a workflow check. Use `TEST` clips for held-out evaluation.
- **Published benchmark.** The SimpsonEF authors report **4.02 percentage points of mean absolute EF error** and **R² = 0.804** on the **1,277 EchoNet-Dynamic TEST videos**. Their rerun of the original EchoNet-Dynamic baseline reports **4.01 points** and **R² = 0.815** on those same videos. The local project verified the demo workflow and uses the authors’ figures for the full benchmark. [Authors’ results](https://gowthamaanp.github.io/simpsonef/#results)
- **Attribution for a public explanation.** Describe the project as a local review studio built around the authors’ pretrained SimpsonEF weights. Check permission before sharing dataset footage or a recording that contains it. [Checkpoint licence](https://github.com/gowthamaanp/simpsonef/blob/b78e18dc0371458f59a6b3df7089c60c7e797cbf/MODEL_LICENSE.md) · [Dataset agreement](https://echonet.github.io/dynamic/#access)

## Run locally

From the project root, use the Python interpreter with PyTorch installed.

```powershell
python app/demo_server.py --port 8766
```

Open [Echo Review](http://127.0.0.1:8766), select the AVI, and click **Run Inference**. See the [README](../README.md) for the Windows interpreter path and dependency setup.
