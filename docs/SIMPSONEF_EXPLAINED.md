# How SimpsonEF estimates ejection fraction

SimpsonEF was developed by Gowthamaan Palani and Ganapathy Krishnamurthi at IIT Madras. This project runs their published 2026 model using the released FrameTracer, BeatFinder, and BeatTracer checkpoints. The studio provides local inference, synchronized views, the volume curve, and MP4 export. The authors provide the trained models and EF calculation. [Project and paper](https://gowthamaanp.github.io/simpsonef/) · [Pinned source and checkpoints](https://github.com/gowthamaanp/simpsonef/tree/b78e18dc0371458f59a6b3df7089c60c7e797cbf)

## From an echo video to an EF estimate

1. **FrameTracer** predicts 42 points on every frame. Two points define the left ventricle’s long axis and 40 points define the endpoints of 20 chords across the cavity. Each prediction uses a window of nearby frames. The resulting tracings produce the volume curve shown in the studio.
2. **BeatFinder** uses a small bidirectional GRU to read how the chord widths change over time. It pairs **end-diastole (ED)**, near the end of filling, with **end-systole (ES)**, near the end of contraction.
3. **BeatTracer** refines each ED and ES tracing together using temporal windows around both frames. At inference it averages predictions over 15 scaled and rotated versions of the input. Its refined tracings replace the frame-by-frame ones on the marked ED and ES frames in the overlay.
4. **Simpson’s method of disks** uses the long axis and 20 chord widths to estimate a volume for each phase. For each beat, EF is `100 × (1 − ES volume / ED volume)`. The reported EF is the median across beats. The authors also provide a calibrated **90% prediction interval**.

The studio uses the authors’ single-plane pipeline for apical four-chamber clips and keeps the full 15-copy inference enabled. The curve is in image-space cubic pixels. It lacks the physical scale needed to express volume in millilitres. [Upstream pipeline](https://github.com/gowthamaanp/simpsonef/blob/b78e18dc0371458f59a6b3df7089c60c7e797cbf/src/pipeline.py)

## Reported accuracy

| Evaluation | EF mean absolute error | R² |
| --- | ---: | ---: |
| SimpsonEF on all 1,277 EchoNet-Dynamic test videos, single-plane | **4.02 percentage points** | **0.804** |
| EchoNet-Dynamic baseline rerun by the SimpsonEF authors on the same test videos | **4.01 percentage points** | **0.815** |
| SimpsonEF on 50 CAMUS test patients, zero-shot and biplane | **5.08 percentage points** | **0.710** |

The 4.02-point error is the average absolute difference between the predicted EF and the dataset reference, expressed in EF percentage points. The EchoNet-Dynamic comparison is essentially tied on MAE. The reason to use SimpsonEF here is that viewers can inspect the specific tracings used in the calculation. These are the authors’ benchmark results. This studio has not independently rerun all 1,277 videos. [Authors’ benchmark table](https://gowthamaanp.github.io/simpsonef/#results) · [Repository results](https://github.com/gowthamaanp/simpsonef#simpsonef)

The published checkpoints are for non-commercial research use. Keep original EchoNet-Dynamic clips private unless you have permission to publish them. [Checkpoint licence](https://github.com/gowthamaanp/simpsonef/blob/b78e18dc0371458f59a6b3df7089c60c7e797cbf/MODEL_LICENSE.md) · [Dataset agreement](https://echonet.github.io/dynamic/#access)
