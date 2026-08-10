#!/usr/bin/env python3
"""
NEF to JPG Converter
Recursively converts all NEF files in a source folder to JPG format while preserving quality.
Creates output folder structure: NEFConverted_<OriginalFolderName>
"""

import shutil
import subprocess
import sys
import logging
from pathlib import Path
import rawpy
from PIL import Image

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class NEFConverter:
    """Convert NEF files to JPG with quality preservation."""
    
    def __init__(self, source_path: str, quality: int = 95, copy_exif: bool = True):
        """
        Initialize converter.
        
        Args:
            source_path: Path to source folder containing NEF files
            quality: JPG quality (1-100, default 95)
            copy_exif: Copy EXIF metadata from NEF to JPG (requires exiftool)
        """
        self.source_path = Path(source_path)
        self.quality = quality
        self.exiftool = shutil.which('exiftool') if copy_exif else None
        self.conversion_stats = {
            'total': 0,
            'successful': 0,
            'failed': 0,
            'failed_files': []
        }
        
        if not self.source_path.exists():
            raise ValueError(f"Source path does not exist: {source_path}")
        
        if not self.source_path.is_dir():
            raise ValueError(f"Source path is not a directory: {source_path}")
    
    def get_output_folder(self) -> Path:
        """Generate output folder path based on source folder name."""
        source_name = self.source_path.name
        parent_dir = self.source_path.parent
        output_name = f"NEFConverted_{source_name}"
        return parent_dir / output_name
    
    def find_nef_files(self) -> list:
        """Recursively find all NEF files in source folder (case-insensitive)."""
        nef_files = [
            p for p in self.source_path.rglob("*")
            if p.is_file() and p.suffix.lower() == '.nef'
        ]
        return sorted(nef_files)
    
    def _copy_exif(self, nef_path: Path, jpg_path: Path) -> None:
        """Copy EXIF metadata from the NEF to the JPG using exiftool, if available."""
        if not self.exiftool:
            return
        try:
            subprocess.run(
                [self.exiftool, '-overwrite_original', '-TagsFromFile',
                 str(nef_path), '-all:all', '-icc_profile', str(jpg_path)],
                check=True, capture_output=True,
            )
        except subprocess.CalledProcessError as e:
            logger.warning(f"EXIF copy skipped for {jpg_path.name}: {e.stderr.decode(errors='replace').strip()}")
    
    def convert_nef_to_jpg(self, nef_path: Path, jpg_path: Path) -> bool:
        """
        Convert single NEF file to JPG.
        
        Args:
            nef_path: Path to NEF file
            jpg_path: Path to output JPG file
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Read and demosaic the NEF at full resolution with camera settings
            with rawpy.imread(str(nef_path)) as raw:
                rgb_array = raw.postprocess(
                    use_camera_wb=True,          # respect in-camera white balance
                    no_auto_bright=True,         # do not alter exposure
                    output_bps=8,                # 8-bit output for JPEG
                    demosaic_algorithm=rawpy.DemosaicAlgorithm.AHD,
                    output_color=rawpy.ColorSpace.sRGB,
                )
            
            image = Image.fromarray(rgb_array)
            
            # Create output directory if it doesn't exist
            jpg_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Save as JPG with high quality, 4:4:4 chroma (no subsampling)
            image.save(
                str(jpg_path),
                'JPEG',
                quality=self.quality,
                subsampling=0,
                optimize=True,
            )
            
            self._copy_exif(nef_path, jpg_path)
            
            logger.info(f"✓ Converted: {nef_path.name} → {jpg_path.name}")
            return True
            
        except Exception as e:
            logger.error(f"✗ Failed to convert {nef_path.name}: {str(e)}")
            self.conversion_stats['failed_files'].append({
                'file': str(nef_path),
                'error': str(e)
            })
            return False
    
    def convert_all(self) -> dict:
        """
        Convert all NEF files in source folder and subfolders.
        
        Returns:
            Dictionary with conversion statistics
        """
        nef_files = self.find_nef_files()
        
        if not nef_files:
            logger.warning("No NEF files found in source folder")
            return self.conversion_stats
        
        output_folder = self.get_output_folder()
        logger.info(f"Found {len(nef_files)} NEF file(s)")
        logger.info(f"Output folder: {output_folder}")
        logger.info(f"Quality setting: {self.quality}")
        logger.info(f"EXIF copy: {'enabled (exiftool)' if self.exiftool else 'disabled'}")
        logger.info("-" * 60)
        
        self.conversion_stats['total'] = len(nef_files)
        
        for index, nef_file in enumerate(nef_files, start=1):
            logger.info(f"[{index}/{len(nef_files)}] {nef_file.relative_to(self.source_path)}")
            # Calculate relative path to preserve folder structure
            relative_path = nef_file.relative_to(self.source_path)
            
            # Create output path with JPG extension
            jpg_output_path = output_folder / relative_path.with_suffix('.jpg')
            
            # Convert file
            if self.convert_nef_to_jpg(nef_file, jpg_output_path):
                self.conversion_stats['successful'] += 1
            else:
                self.conversion_stats['failed'] += 1
        
        return self.conversion_stats
    
    def print_summary(self):
        """Print conversion summary."""
        logger.info("-" * 60)
        logger.info("CONVERSION SUMMARY")
        logger.info(f"Total files: {self.conversion_stats['total']}")
        logger.info(f"Successful: {self.conversion_stats['successful']}")
        logger.info(f"Failed: {self.conversion_stats['failed']}")
        
        if self.conversion_stats['failed_files']:
            logger.info("\nFailed conversions:")
            for failed in self.conversion_stats['failed_files']:
                logger.info(f"  - {failed['file']}: {failed['error']}")


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: python nef_converter.py <source_folder> [quality]")
        print("Example: python nef_converter.py /path/to/photos 95")
        sys.exit(1)
    
    source_folder = sys.argv[1]
    quality = int(sys.argv[2]) if len(sys.argv) > 2 else 95
    
    try:
        converter = NEFConverter(source_folder, quality=quality)
        stats = converter.convert_all()
        converter.print_summary()
    except Exception as e:
        logger.error(f"Fatal error: {str(e)}")
        sys.exit(1)
    
    # Non-zero exit if nothing converted while files were present
    if stats['total'] and not stats['successful']:
        sys.exit(2)


if __name__ == "__main__":
    main()
