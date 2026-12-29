"""Build local synthetic review videos from the labeled 15-second grid."""
from pathlib import Path

from PIL import Image

from .data import fixtures, read_json


def build_clips(output):
    import av

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for row in read_json("labels.json"):
        if row["sequence_id"] not in ("checkout", "reception"):
            continue
        path = output / (row["sequence_id"] + ".mp4")
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite {path}. Choose a fresh output directory.")
        with av.open(str(path), "w") as video:
            stream = video.add_stream("libx264", rate=1)
            stream.pix_fmt = "yuv420p"
            stream.options = {"crf": "16", "preset": "veryfast"}
            for start, last, _, name in row["labels"]:
                with Image.open(fixtures() / "media" / name) as image:
                    if start == 0:
                        stream.width, stream.height = image.size
                    for second in range(start, last + 15):
                        frame = av.VideoFrame.from_image(image)
                        frame.pts = second
                        video.mux(stream.encode(frame))
            video.mux(stream.encode())
        print(f"Generated mock video {path}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("fixtures/media"))
    args = parser.parse_args()
    try:
        build_clips(args.out)
    except ImportError as exc:
        raise SystemExit('Install the video dependency with python -m pip install -e ".[test]"') from exc
    except OSError as exc:
        raise SystemExit(str(exc)) from exc
