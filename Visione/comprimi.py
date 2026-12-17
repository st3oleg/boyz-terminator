"""Crea una copia MP4 per la consultazione senza sovrascrivere file."""
import argparse
import subprocess
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    args = parser.parse_args()
    if not args.video.is_file():
        parser.error(f"File assente: {args.video}")
    output = args.video.with_name(args.video.stem + "_h264.mp4")
    if output.exists():
        parser.error(f"File già presente: {output}")
    subprocess.run([
        get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-n",
        "-i", str(args.video.resolve()), "-map", "0:v:0", "-c:v", "libx264",
        "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-fps_mode", "passthrough", "-movflags", "+faststart", str(output.resolve())
    ], check=True)
    print(f"{output}: {args.video.stat().st_size/1e6:.2f} -> {output.stat().st_size/1e6:.2f} MB")


if __name__ == "__main__":
    main()
