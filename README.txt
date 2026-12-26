PDF Newspaper Knowledge Management System
==========================================

Quick Start:
  uv run python main.py

Key Shortcuts:
  Ctrl + Shift + P  : Launch Command Palette
  C                 : Toggle Reading / Clipping Mode
  Ctrl + O          : Open PDF Newspaper
  Ctrl + S          : Add Selection to Clip Basket
  Ctrl + Shift + S  : Save All Basket Items (Batch Export)
  Ctrl + F          : Search Knowledge Library

Architecture:
  - PDFium engine for PDF rendering.
  - Interactive 8-handle selection box region editing.
  - Clip basket and async OCR export.
  - Image preparation pipeline in prep_photos.py for AI model processing.
