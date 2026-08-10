#!/usr/bin/env python3
"""
Test suite for nef_converter.py

Covers:
  1. Recursive NEF discovery (including case-insensitive extensions)
  2. Output folder naming: NEFConverted_<OriginalFolderName>
  3. Folder structure preservation
  4. Skip-on-failure behaviour (corrupt/unreadable NEF files)
  5. JPEG quality settings actually applied
  6. Optional integration test against a real NEF file

Run with:
    python -m unittest test_nef_converter -v

To include the real-file integration test, place one or more genuine .NEF
files in ./nef_test_samples/ (or set NEF_SAMPLE_DIR) and re-run.
"""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from nef_converter import NEFConverter


def make_fake_raw(width=64, height=48):
    """Build an object that mimics the rawpy context manager returning RGB data."""
    rgb = np.zeros((height, width, 3), dtype=np.uint8)
    # Simple gradient + color blocks so JPEG output is non-trivial
    rgb[:, :, 0] = np.linspace(0, 255, width, dtype=np.uint8)
    rgb[:, :, 1] = np.linspace(0, 255, height, dtype=np.uint8)[:, None]
    rgb[height // 2:, width // 2:, 2] = 200

    raw = mock.MagicMock()
    raw.postprocess.return_value = rgb
    ctx = mock.MagicMock()
    ctx.__enter__.return_value = raw
    ctx.__exit__.return_value = False
    return ctx, raw


class TestFolderLayout(unittest.TestCase):
    """Discovery + output path behaviour (no raw decoding involved)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='nef_test_'))
        self.source = self.tmp / 'Vacation2026'
        (self.source / 'Day1' / 'Morning').mkdir(parents=True)
        (self.source / 'Day2').mkdir(parents=True)

        # NEF files at multiple depths, mixed case extensions
        self.nef_files = [
            self.source / 'DSC_0001.NEF',
            self.source / 'Day1' / 'DSC_0002.NEF',
            self.source / 'Day1' / 'Morning' / 'DSC_0003.nef',
            self.source / 'Day2' / 'DSC_0004.NEF',
        ]
        for f in self.nef_files:
            f.write_bytes(b'not-a-real-nef')

        # Non-NEF files that must be ignored
        (self.source / 'notes.txt').write_text('ignore me')
        (self.source / 'Day2' / 'preview.jpg').write_bytes(b'\xff\xd8\xff')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_output_folder_name(self):
        conv = NEFConverter(str(self.source))
        self.assertEqual(conv.get_output_folder(), self.tmp / 'NEFConverted_Vacation2026')

    def test_finds_all_nef_recursively(self):
        conv = NEFConverter(str(self.source))
        found = conv.find_nef_files()
        self.assertEqual(len(found), 4, f"expected 4 NEF files, got {found}")
        self.assertEqual(set(found), set(self.nef_files))

    def test_ignores_non_nef_files(self):
        conv = NEFConverter(str(self.source))
        for f in conv.find_nef_files():
            self.assertEqual(f.suffix.lower(), '.nef')

    def test_rejects_missing_source(self):
        with self.assertRaises(ValueError):
            NEFConverter(str(self.tmp / 'does_not_exist'))

    def test_rejects_file_as_source(self):
        with self.assertRaises(ValueError):
            NEFConverter(str(self.source / 'notes.txt'))


class TestConversionWithMockedRaw(unittest.TestCase):
    """End-to-end conversion flow with raw decoding mocked out."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='nef_test_'))
        self.source = self.tmp / 'Shoot_A'
        (self.source / 'sub' / 'deeper').mkdir(parents=True)
        (self.source / 'DSC_1.NEF').write_bytes(b'x')
        (self.source / 'sub' / 'DSC_2.NEF').write_bytes(b'x')
        (self.source / 'sub' / 'deeper' / 'DSC_3.nef').write_bytes(b'x')
        self.output = self.tmp / 'NEFConverted_Shoot_A'

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_converts_all_and_preserves_structure(self):
        ctx, _ = make_fake_raw()
        with mock.patch('nef_converter.rawpy.imread', return_value=ctx):
            conv = NEFConverter(str(self.source), quality=95, copy_exif=False)
            stats = conv.convert_all()

        self.assertEqual(stats['total'], 3)
        self.assertEqual(stats['successful'], 3)
        self.assertEqual(stats['failed'], 0)

        expected = [
            self.output / 'DSC_1.jpg',
            self.output / 'sub' / 'DSC_2.jpg',
            self.output / 'sub' / 'deeper' / 'DSC_3.jpg',
        ]
        for jpg in expected:
            self.assertTrue(jpg.exists(), f"missing {jpg}")
            with Image.open(jpg) as im:
                self.assertEqual(im.format, 'JPEG')

    def test_source_files_untouched(self):
        ctx, _ = make_fake_raw()
        with mock.patch('nef_converter.rawpy.imread', return_value=ctx):
            NEFConverter(str(self.source), copy_exif=False).convert_all()
        self.assertEqual(len(list(self.source.rglob('*.NEF'))), 2)
        self.assertEqual(len(list(self.source.rglob('*.nef'))), 1)
        self.assertEqual(len(list(self.source.rglob('*.jpg'))), 0)

    def test_quality_settings_applied(self):
        """quality=95 + no chroma subsampling must be passed to PIL."""
        ctx, _ = make_fake_raw()
        with mock.patch('nef_converter.rawpy.imread', return_value=ctx), \
                mock.patch.object(Image.Image, 'save', autospec=True) as save:
            conv = NEFConverter(str(self.source), quality=95, copy_exif=False)
            conv.convert_all()

        self.assertEqual(save.call_count, 3)
        _, kwargs = save.call_args
        self.assertEqual(kwargs['quality'], 95)
        self.assertEqual(kwargs['subsampling'], 0)

    def test_raw_decoded_with_quality_options(self):
        ctx, raw = make_fake_raw()
        with mock.patch('nef_converter.rawpy.imread', return_value=ctx):
            NEFConverter(str(self.source), copy_exif=False).convert_all()

        _, kwargs = raw.postprocess.call_args
        self.assertTrue(kwargs['use_camera_wb'])
        self.assertTrue(kwargs['no_auto_bright'])
        self.assertEqual(kwargs['output_bps'], 8)

    def test_skips_failures_and_continues(self):
        """A corrupt file must be skipped, not abort the whole run."""
        good_ctx, _ = make_fake_raw()
        calls = {'n': 0}

        def flaky(path):
            calls['n'] += 1
            if 'DSC_2' in str(path):
                raise OSError('unsupported / corrupt raw data')
            new_ctx, _ = make_fake_raw()
            return new_ctx

        with mock.patch('nef_converter.rawpy.imread', side_effect=flaky):
            conv = NEFConverter(str(self.source), copy_exif=False)
            stats = conv.convert_all()

        self.assertEqual(stats['total'], 3)
        self.assertEqual(stats['successful'], 2)
        self.assertEqual(stats['failed'], 1)
        self.assertEqual(len(stats['failed_files']), 1)
        self.assertIn('DSC_2', stats['failed_files'][0]['file'])
        # The other two still landed on disk
        self.assertTrue((self.output / 'DSC_1.jpg').exists())
        self.assertTrue((self.output / 'sub' / 'deeper' / 'DSC_3.jpg').exists())

    def test_empty_source_folder(self):
        empty = self.tmp / 'Empty'
        empty.mkdir()
        stats = NEFConverter(str(empty), copy_exif=False).convert_all()
        self.assertEqual(stats['total'], 0)
        self.assertFalse((self.tmp / 'NEFConverted_Empty').exists())


SAMPLE_DIR = Path(os.environ.get(
    'NEF_SAMPLE_DIR',
    Path(__file__).parent / 'nef_test_samples',
))


@unittest.skipUnless(
    SAMPLE_DIR.is_dir() and any(
        p.suffix.lower() == '.nef' for p in SAMPLE_DIR.rglob('*') if p.is_file()
    ),
    f"no real .NEF samples found in {SAMPLE_DIR}",
)
class TestRealNEFIntegration(unittest.TestCase):
    """Runs only when genuine NEF files are available."""

    def test_real_conversion(self):
        tmp = Path(tempfile.mkdtemp(prefix='nef_real_'))
        try:
            source = tmp / 'RealSamples'
            shutil.copytree(SAMPLE_DIR, source)
            conv = NEFConverter(str(source), quality=95)
            stats = conv.convert_all()
            conv.print_summary()

            self.assertGreater(stats['successful'], 0, 'no real NEF converted')
            for jpg in (tmp / 'NEFConverted_RealSamples').rglob('*.jpg'):
                with Image.open(jpg) as im:
                    self.assertEqual(im.format, 'JPEG')
                    self.assertGreater(im.width, 100)
                    self.assertGreater(im.height, 100)
                self.assertGreater(jpg.stat().st_size, 50_000,
                                   'JPEG suspiciously small for a full-res raw')
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
