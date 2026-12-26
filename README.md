# PDF Article Clipper & Newspaper Knowledge Manager

A PySide6 desktop application for reading PDF newspapers, clipping article regions, running OCR, organizing clips with tags, and downloading e-papers.

## Features

- **PDF Reader**: Canvas viewer with High-DPI support for daily e-papers.
- **Region Clipping**: Select and clip rectangular article sections into a basket.
- **ePaper Downloader**: Download English newspaper editions (Economic Times, Mint, Financial Express, Business Standard, Times of India, Indian Express) directly into the PDF reader.
- **Command Palette (`Ctrl+Shift+P` / `Ctrl+K`)**: Quick command navigation.
- **Knowledge Library & Export**: Save clipped articles with tags, metadata, and export to PDF or ZIP archives.

## Usage

Run with `uv`:
```bash
uv run python main.py
```
Or with standard Python:
```bash
python main.py
```

### Keybindings
- `Ctrl+O`: Open PDF file from disk
- `Ctrl+D`: Download English Newspaper
- `Ctrl+Shift+P` / `Ctrl+K`: Open Command Palette
- `C`: Toggle Reading / Clipping mode
- `Ctrl+S`: Add selection to basket

