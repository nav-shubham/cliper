"""
prep_photos.py

Prepares saved JPEG article files or phone-camera photos for faster,
more accurate reading by AI vision models (Antigravity, Gemini, GPT-4o, Claude).

Optimizations for AI Reading Models & Ultra-Low File Size:
  1. Fixes EXIF orientation transpose.
  2. Resizes so the longest side is capped at 1800px (matches AI vision 2x2 tile grid, 60-80% smaller files).
  3. Converts to single-channel high-contrast grayscale ('L').
  4. Boosts contrast (1.4x) to make text edges stand out razor-sharp for AI tokenizers.
  5. Saves optimized, progressive JPEG (Quality 75, optimize=True).

Usage:
    python prep_photos.py [path/to/articles_or_photos_folder] [--in-place]

Examples:
    uv run python prep_photos.py Articles
    uv run python prep_photos.py Articles --in-place
"""

import os
import sys
from pathlib import Path
from PIL import Image, ImageOps, ImageEnhance

MAX_DIMENSION = 1800      # 1800px long-edge cap (optimal for AI vision tokenizers & low byte size)
JPEG_QUALITY = 75         # 75 quality is the sweet spot for crisp text vs minimal file size
CONTRAST_FACTOR = 1.4     # 1.4x contrast boost for sharp text boundary recognition

VALID_EXTENSIONS = (".jpg", ".jpeg", ".png")

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_FOLDER = SCRIPT_DIR / "Articles"


def prep_photo_image(
    img: Image.Image,
    max_dimension: int = MAX_DIMENSION,
    contrast_factor: float = CONTRAST_FACTOR,
    grayscale: bool = True,
) -> Image.Image:
    """
    Applies full prep_photos processing pipeline to a PIL Image object:
    1. Fixes EXIF orientation transpose.
    2. Resizes long-edge to max_dimension (1800px cap).
    3. Converts to grayscale for high text contrast.
    4. Boosts contrast (1.4x) for AI vision model text reading.
    """
    img = ImageOps.exif_transpose(img)
    if max(img.width, img.height) > max_dimension:
        img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

    if grayscale and img.mode != "L":
        img = img.convert("L")
    elif not grayscale and img.mode != "RGB":
        img = img.convert("RGB")

    img = ImageEnhance.Contrast(img).enhance(contrast_factor)
    return img


def save_prep_photo_jpg(
    img: Image.Image,
    dst_path: Path,
    quality: int = JPEG_QUALITY,
    grayscale: bool = True,
) -> Path:
    """Prepares PIL Image via prep_photos pipeline and saves optimized, compact JPEG."""
    dst_path = Path(dst_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    prep_img = prep_photo_image(img, max_dimension=MAX_DIMENSION, contrast_factor=CONTRAST_FACTOR, grayscale=grayscale)
    prep_img.save(dst_path, "JPEG", quality=quality, optimize=True, progressive=True)
    return dst_path


def process_image_file(src_path: Path, dst_path: Path, grayscale: bool = True) -> bool:
    """Prepares and optimizes image file on disk via prep_photos."""
    try:
        img = Image.open(src_path)
        save_prep_photo_jpg(img, dst_path, quality=JPEG_QUALITY, grayscale=grayscale)
        return True
    except Exception as e:
        print(f"Error processing {src_path.name}: {e}")
        return False


def process_directory(folder_path: Path, in_place: bool = False):
    """Recursively processes all images in target directory."""
    folder_path = Path(folder_path).resolve()
    if not folder_path.exists():
        print(f"Error: Folder '{folder_path}' does not exist.")
        return

    image_files = []
    for root, _, files in os.walk(folder_path):
        for f in files:
            if f.lower().endswith(VALID_EXTENSIONS):
                image_files.append(Path(root) / f)

    if not image_files:
        print(f"No valid image files found in {folder_path}.")
        return

    print(f"Found {len(image_files)} image(s) in '{folder_path}'. Processing through prep_photos...\n")

    total_before = 0
    total_after = 0
    processed_count = 0

    out_dir = folder_path if in_place else (SCRIPT_DIR / "Articles_AI_Prepared")

    for src_path in image_files:
        before_size = src_path.stat().st_size
        total_before += before_size

        if in_place:
            dst_path = src_path
        else:
            rel_path = src_path.relative_to(folder_path)
            dst_path = out_dir / rel_path

        success = process_image_file(src_path, dst_path, grayscale=True)
        if success:
            after_size = dst_path.stat().st_size
            total_after += after_size
            processed_count += 1
            print(f"[OK] {src_path.name}: {before_size / 1024:.0f} KB -> {after_size / 1024:.0f} KB")

    if total_before > 0:
        reduction = (1 - total_after / total_before) * 100
        print(f"\nSuccessfully processed {processed_count}/{len(image_files)} image(s).")
        print(f"Total size: {total_before / 1024 / 1024:.2f} MB -> {total_after / 1024 / 1024:.2f} MB ({reduction:.1f}% reduction)")
        print(f"Output folder: {out_dir}")


def main():
    in_place = "--in-place" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--in-place"]

    if len(args) == 1:
        target_folder = Path(args[0])
    else:
        target_folder = DEFAULT_FOLDER
        print(f"No folder specified. Using default Articles folder: {target_folder}\n")

    process_directory(target_folder, in_place=in_place)


if __name__ == "__main__":
    main()
