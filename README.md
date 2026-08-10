# NEF → JPG Converter

Recursively converts Nikon NEF raw files to high-quality JPEGs, mirroring the
source folder structure into a sibling folder named `NEFConverted_<SourceFolderName>`.

## Setup

A virtual environment is already created at `/Users/sovanmisra/Documents/.venv-nef`.
To recreate it elsewhere:

```bash
python3 -m venv .venv-nef
.venv-nef/bin/pip install -r requirements.txt
```

Optional (for EXIF/ICC metadata preservation):

```bash
brew install exiftool
```

Without `exiftool` the conversion still works; only metadata copying is skipped.

> Note: this project lives in `~/Documents/nef-tools/` rather than `~/Documents/`
> directly, because macOS privacy protection (TCC) prevents Python from listing
> the `~/Documents` folder itself, which breaks module imports.

## Usage

```bash
/Users/sovanmisra/Documents/.venv-nef/bin/python nef_converter.py <source_folder> [quality]
```

Examples:

```bash
# default quality 95
.venv-nef/bin/python nef_converter.py ~/Pictures/Vacation2026

# explicit quality
.venv-nef/bin/python nef_converter.py ~/Pictures/Vacation2026 95
```

Given `~/Pictures/Vacation2026`, output is written to
`~/Pictures/NEFConverted_Vacation2026`, preserving all subfolders.

## Behaviour

- Recursive discovery of `.NEF` / `.nef` (case-insensitive); other files ignored.
- Source files are never modified; output goes to a separate tree.
- Failures are logged and skipped; the run continues and a summary is printed.
- Exit code `2` if NEF files were found but none converted.

## Quality settings

- `use_camera_wb=True` — in-camera white balance, no color guessing.
- `no_auto_bright=True` — exposure is not silently altered.
- Full sensor resolution, AHD demosaic, sRGB output, 8-bit for JPEG.
- JPEG `quality=95`, `subsampling=0` (4:4:4, no chroma loss), `optimize=True`.

Typical result for a 12 MP NEF: ~4.2 MB JPEG at 2844×4284.

## Tests

```bash
/Users/sovanmisra/Documents/.venv-nef/bin/python -m unittest test_nef_converter -v
```

11 unit tests use a mocked raw decoder to verify discovery, output naming,
structure preservation, quality parameters and skip-on-failure behaviour.

An integration test runs against real raw files placed in `nef_test_samples/`
(or the directory given by `NEF_SAMPLE_DIR`); it is skipped when none are present.
A Nikon D3 sample is already included there.
# NEF-Converter
