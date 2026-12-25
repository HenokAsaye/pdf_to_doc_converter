"""Checks on user-supplied input and output paths."""

from __future__ import annotations

import os


class ValidationError(Exception):
    """Raised when user-supplied input or output paths are not usable."""


def validate_input_path(input_path: str) -> str:
    """Check that input_path exists, is a file, and ends in .pdf.

    Returns input_path unchanged. Raises ValidationError with a clear,
    user-facing message otherwise.
    """
    if not os.path.exists(input_path):
        raise ValidationError(f"Input file not found: '{input_path}'")

    if not os.path.isfile(input_path):
        raise ValidationError(f"Input path is not a file: '{input_path}'")

    if os.path.splitext(input_path)[1].lower() != ".pdf":
        raise ValidationError(f"Input file is not a PDF (expected a .pdf file): '{input_path}'")

    return input_path


def default_output_path(input_path: str) -> str:
    """Derive the default .docx path for a PDF: same location and base
    name, with the extension replaced by .docx."""
    root, _ext = os.path.splitext(input_path)
    return f"{root}.docx"


def default_debug_path(path: str) -> str:
    """Derive the path of the debug PDF that goes with a PDF or .docx: same
    folder and base name, with debug_ in front as pdf2docx names it."""
    folder, name = os.path.split(path)
    return os.path.join(folder, f"debug_{os.path.splitext(name)[0]}.pdf")


def check_overwrite(output_path: str, force: bool) -> None:
    """Raise ValidationError if output_path already exists and force is
    False."""
    if os.path.exists(output_path) and not force:
        raise ValidationError(
            f"Output file already exists: '{output_path}'. Use --force to overwrite it."
        )
