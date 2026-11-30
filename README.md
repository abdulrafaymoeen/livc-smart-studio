# <sub>Console</sub> LIVC Smart Studio

**Project date** · February 2026

Turn a video or a folder of clips into an editable story sequence. LIVC stands for **Local Intelligent Video Curator**.

**Legacy prototype** by AbdulRafay Moeen.

![LIVC Smart Studio editor](docs/screenshot.png)

- Analyze footage to find scene boundaries and rank shots for visual quality and content.
- Use Story Mode to assemble a hook, an intro, a main sequence, and highlights, or keep clips in chronological order.
- Reorder or remove clips, set a target duration and aspect ratio, and render the timeline as an MP4 with FFmpeg.

The current renderer takes one timeline per export. Batch generation of several shorts was part of the original design. Publication checks cover the source and startup, with live analysis and rendering outside the review.

## Run locally

Use Python 3.12 or later, Node.js 22 or later, and FFmpeg on your `PATH`. Set up a virtual environment and install the Python packages with `python -m pip install -r requirements.txt`.

In one terminal at the repository root:

```sh
python -m uvicorn src.server.app:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```sh
cd src/web
npm ci
npm run dev
```

Open [the local editor](http://127.0.0.1:5173/). Paste the path to a folder of MP4 or MOV clips and press Enter. Analyze a video, then arrange the selected shots on the timeline before exporting. Model weights may download on first analysis. Media, analysis caches, and exports live in the selected project folder.

## License and credits

The [Console Personal Use License](LICENSE) covers AbdulRafay Moeen's original material. Personal use and testing are free. Commercial use requires prior written permission. Third-party libraries and models retain their own terms. The release excludes media and model checkpoints.

Model sources include [OpenCLIP ViT-L/14](https://huggingface.co/laion/CLIP-ViT-L-14-laion2B-s32B-b82K), the [Improved Aesthetic Predictor](https://github.com/christophschuhmann/improved-aesthetic-predictor), and [Ultralytics YOLO](https://github.com/ultralytics/ultralytics).
