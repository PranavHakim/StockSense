#!/usr/bin/env python3
"""StockSense build script.

Usage:
    python build.py              # Build with current version
    python build.py --version v1.0.0  # Build with specific version
    python build.py --clean       # Clean build
    python build.py --test        # Run tests only
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from core.metadata import APP_NAME, APP_VERSION
from gui.assets import get_window_icon_svg


def run_command(cmd, cwd=None, check=True, capture_output=False, text=False):
    """Run a command and return the result."""
    print(f"Running: {' '.join(cmd) if isinstance(cmd, list) else cmd}")
    result = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=capture_output, text=text)
    if check and result.returncode != 0:
        print(f"Command failed with exit code {result.returncode}")
        sys.exit(result.returncode)
    return result


def generate_icon() -> Path:
    """Generate multi-size ICO from embedded SVG assets."""
    assets_dir = Path("assets")
    assets_dir.mkdir(exist_ok=True)
    ico_path = assets_dir / "stocksense.ico"
    
    # Import here to avoid PySide6 dependency at module level
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtGui import QPixmap, QImage, QPainter
    from PySide6.QtCore import QSize, Qt, QByteArray
    
    svg_content = get_window_icon_svg()
    renderer = QSvgRenderer(QByteArray(svg_content.encode('utf-8')))
    
    # Create multi-size icon
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = []
    
    for size in sizes:
        image = QImage(QSize(size, size), QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        images.append(image)
    
    # Save as ICO
    images[0].save(str(ico_path), format="ICO", sizes=[(s, s) for s in sizes])
    print(f"Generated icon: {ico_path}")
    return ico_path


def clean_build():
    """Clean build artifacts."""
    dirs_to_clean = ['build', 'dist', '__pycache__', 'assets']
    for d in dirs_to_clean:
        if os.path.exists(d):
            print(f"Removing {d}")
            shutil.rmtree(d)
    
    # Clean __pycache__ in subdirectories
    for root, dirs, files in os.walk('.'):
        for d in dirs:
            if d == '__pycache__':
                path = os.path.join(root, d)
                print(f"Removing {path}")
                shutil.rmtree(path, ignore_errors=True)


def run_tests():
    """Run tests."""
    print("Running tests...")
    result = run_command([sys.executable, '-m', 'pytest', 'tests/', '-v'], check=False)
    return result.returncode == 0


def build_executable():
    """Build the executable with PyInstaller."""
    print("Building executable...")
    
    # Generate icon
    icon_path = generate_icon()
    
    # PyInstaller command with hidden imports for PySide6 and pyqtgraph
    cmd = [
        sys.executable, '-m', 'PyInstaller',
        '--clean',
        '--noconfirm',
        '--onefile',
        '--windowed',
        f'--name={APP_NAME}',
        f'--icon={icon_path}',
        '--hidden-import=PySide6',
        '--hidden-import=PySide6.QtCore',
        '--hidden-import=PySide6.QtWidgets',
        '--hidden-import=PySide6.QtGui',
        '--hidden-import=PySide6.QtSvg',
        '--hidden-import=PySide6.QtNetwork',
        '--hidden-import=pyqtgraph',
        '--hidden-import=pyqtgraph.opengl',
        '--hidden-import=gui',
        '--hidden-import=gui.views',
        '--hidden-import=gui.views.market_view',
        '--hidden-import=gui.views.research_view',
        '--hidden-import=gui.views.portfolio_view',
        '--hidden-import=gui.views.news_view',
        '--hidden-import=gui.workers',
        '--hidden-import=gui.theme',
        '--hidden-import=gui.assets',
        '--hidden-import=gui.app',
        '--hidden-import=core.settings',
        '--hidden-import=core.metadata',
        '--collect-all=gui',
        '--collect-all=api',
        '--collect-all=core',
        '--collect-all=utils',
        'main.py',
    ]

    run_command(cmd)
    
    # Verify executable exists
    exe_path = Path(f'dist/{APP_NAME}/{APP_NAME}.exe')
    if exe_path.exists():
        print(f"Build successful: {exe_path}")
        return True
    else:
        print("Build failed: executable not found")
        return False


def verify_executable():
    """Verify the executable works."""
    print("Verifying executable...")
    exe_path = Path(f'dist/{APP_NAME}/{APP_NAME}.exe')
    if not exe_path.exists():
        print("Executable not found")
        return False
    
    # Test basic import
    result = run_command([str(exe_path), '-c', 'import sys; print("OK")'], check=False)
    return result.returncode == 0


def create_archive(version):
    """Create a distribution archive."""
    print("Creating archive...")
    dist_dir = Path(f'dist/{APP_NAME}')
    if not dist_dir.exists():
        print("Distribution directory not found")
        return False
    
    archive_name = f"{APP_NAME}-{version}-windows-x64.zip"
    archive_path = Path(archive_name)
    
    # Remove old archive
    if archive_path.exists():
        archive_path.unlink()
    
    # Create zip
    import zipfile
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for file in dist_dir.rglob('*'):
            if file.is_file():
                arcname = file.relative_to(dist_dir.parent)
                zf.write(file, arcname)
    
    print(f"Archive created: {archive_path} ({archive_path.stat().st_size / 1024 / 1024:.1f} MB)")
    return True


def main():
    parser = argparse.ArgumentParser(description='Build StockSense')
    parser.add_argument('--version', help='Version string (e.g., v1.0.0)')
    parser.add_argument('--clean', action='store_true', help='Clean before build')
    parser.add_argument('--test', action='store_true', help='Run tests only')
    parser.add_argument('--no-verify', action='store_true', help='Skip executable verification')
    args = parser.parse_args()
    
    # Change to script directory
    script_dir = Path(__file__).parent
    os.chdir(script_dir)
    
    if args.clean:
        clean_build()
        return
    
    if args.test:
        success = run_tests()
        sys.exit(0 if success else 1)
    
    # Determine version
    version = args.version or APP_VERSION
    
    # Ensure version starts with v
    if not version.startswith('v'):
        version = f"v{version}"
    
    print(f"Building {APP_NAME} {version}")
    
    # Run tests first
    if not run_tests():
        print("Tests failed, but continuing with build...")
    
    # Clean previous build
    clean_build()
    
    # Build
    if not build_executable():
        sys.exit(1)
    
    # Verify
    if not args.no_verify:
        if not verify_executable():
            print("Executable verification failed")
            sys.exit(1)
    
    # Create archive
    if not create_archive(version):
        print("Archive creation failed")
        sys.exit(1)
    
    print(f"\nBuild complete! Version: {version}")
    print(f"Executable: dist/{APP_NAME}/{APP_NAME}.exe")
    print(f"Archive: {APP_NAME}-{version}-windows-x64.zip")


if __name__ == '__main__':
    main()