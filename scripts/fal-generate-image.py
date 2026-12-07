#!/usr/bin/env python3
"""Generate images with fal's FLUX.1 [dev] text-to-image model.

The key is read from FAL_KEY in the environment, or from a git-ignored
`.env` file at the repository root. Never pass the key on the command line.

Every run is a billable request on the fal account that owns the key.

Usage:
    pip install -r scripts/requirements-fal.txt
    python3 scripts/fal-generate-image.py "a lighthouse at dusk" --out out/
"""
from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "fal-ai/flux/dev"
IMAGE_SIZES = (
    "square_hd", "square", "portrait_4_3", "portrait_16_9",
    "landscape_4_3", "landscape_16_9",
)


def load_env_file(path: Path) -> None:
    """Set FAL_KEY from a KEY=value .env file unless it is already set."""
    if os.environ.get("FAL_KEY") or not path.is_file():
        return
    for line in path.read_text().splitlines():
        name, sep, value = line.strip().partition("=")
        if sep and name.strip() == "FAL_KEY":
            os.environ["FAL_KEY"] = value.strip().strip("'\"")
            return


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("prompt", help="text prompt for the image")
    p.add_argument("--image-size", default="landscape_4_3", choices=IMAGE_SIZES)
    p.add_argument("--num-images", type=int, default=1, choices=range(1, 5))
    p.add_argument("--steps", type=int, default=28, help="inference steps, 1-50")
    p.add_argument("--guidance-scale", type=float, default=3.5, help="1-20")
    p.add_argument("--seed", type=int)
    p.add_argument("--format", dest="output_format", default="jpeg",
                   choices=("jpeg", "png"))
    p.add_argument("--out", type=Path, help="directory to download images into")
    args = p.parse_args(argv)
    if not 1 <= args.steps <= 50:
        p.error("--steps must be between 1 and 50")
    if not 1 <= args.guidance_scale <= 20:
        p.error("--guidance-scale must be between 1 and 20")
    return args


def build_input(args: argparse.Namespace) -> dict:
    data = {
        "prompt": args.prompt,
        "image_size": args.image_size,
        "num_images": args.num_images,
        "num_inference_steps": args.steps,
        "guidance_scale": args.guidance_scale,
        "output_format": args.output_format,
    }
    if args.seed is not None:
        data["seed"] = args.seed
    return data


def download(url: str, dest: Path) -> None:
    if urlparse(url).scheme != "https":
        raise ValueError(f"refusing non-https image URL: {url}")
    with urllib.request.urlopen(url, timeout=60) as resp, dest.open("wb") as f:
        f.write(resp.read())


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    load_env_file(REPO_ROOT / ".env")
    if not os.environ.get("FAL_KEY"):
        print("FAL_KEY is not set (environment or .env).", file=sys.stderr)
        return 2

    import fal_client  # imported late so --help works without the package

    # Submit once and keep the request ID: a second submit is a new paid job.
    handler = fal_client.submit(ENDPOINT, arguments=build_input(args))
    print(f"request_id: {handler.request_id}", file=sys.stderr)
    result = handler.get()

    images = result.get("images", [])
    print(f"seed: {result.get('seed')}", file=sys.stderr)
    for i, image in enumerate(images):
        url = image["url"]
        print(url)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            ext = "png" if args.output_format == "png" else "jpg"
            dest = args.out / f"{handler.request_id}-{i}.{ext}"
            download(url, dest)
            print(f"saved: {dest}", file=sys.stderr)
    if any(result.get("has_nsfw_concepts") or []):
        print("warning: safety checker flagged an image", file=sys.stderr)
    return 0 if images else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
