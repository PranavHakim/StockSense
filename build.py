#!/usr/bin/env python3
"""StockSense build script.

Usage:
    python build.py              # Build with current version
    python build.py --version v0.4.0  # Build with specific version
    python build.py --clean       # Clean build
    python build.py --test        # Run tests only
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def run_command(cmd, cwd=None, check=True, capture_output=False, text=False):
    """Run a command and return the result."""
    print(f"Running: {' '.join(cmd) if isinstance(cmd, list) else cmd}")
    result = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=capture_output, text=text)
    if check and result.returncode != 0:
        print(f"Command failed with exit code {result.returncode}")
        sys.exit(result.returncode)
    return result


def clean_build():
    """Clean build artifacts."""
    dirs_to_clean = ['build', 'dist', '__pycache__']
    for d in dirs_to_clean:
        if os.path.exists(d):
            print(f"Removing {d}")
            shutil.rmtree(d)
    
    # Clean .spec file build artifacts
    for f in Path('.').glob('*.spec'):
        pass  # Keep spec file
    
    # Clean __pycache__ in subdirectories
    for root, dirs, files in os.walk('.'):
        for d in dirs:
            if d == '__pycache__':
                path = os.path.join(root, d)
                print(f"Removing {path}")
                shutil.rmtree(path, ignore_errors=True)


def update_version(version):
    """Update version in settings.py."""
    settings_path = Path('core/settings.py')
    content = settings_path.read_text(encoding='utf-8')
    
    import re
    new_content = re.sub(
        r'app_version: str = ".*?"',
        f'app_version: str = "{version}"',
        content
    )
    
    if new_content == content:
        print("Warning: Version pattern not found in settings.py")
        return False
    
    settings_path.write_text(new_content, encoding='utf-8')
    print(f"Updated version to {version}")
    return True


def run_tests():
    """Run tests."""
    print("Running tests...")
    result = run_command([sys.executable, '-m', 'pytest', 'tests/', '-v'], check=False)
    return result.returncode == 0


def build_executable():
    """Build the executable with PyInstaller."""
    print("Building executable...")
    run_command(['pyinstaller', 'StockSense.spec', '--clean', '--noconfirm'])
    
    # Verify executable exists
    exe_path = Path('dist/StockSense/StockSense.exe')
    if exe_path.exists():
        print(f"Build successful: {exe_path}")
        return True
    else:
        print("Build failed: executable not found")
        return False


def verify_executable():
    """Verify the executable works."""
    print("Verifying executable...")
    exe_path = Path('dist/StockSense/StockSense.exe')
    if not exe_path.exists():
        print("Executable not found")
        return False
    
    # Test basic import
    result = run_command([str(exe_path), '-c', 'import sys; print("OK")'], check=False)
    return result.returncode == 0


def create_archive(version):
    """Create a distribution archive."""
    print("Creating archive...")
    dist_dir = Path('dist/StockSense')
    if not dist_dir.exists():
        print("Distribution directory not found")
        return False
    
    archive_name = f"StockSense-{version}-windows-x64.zip"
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
    parser.add_argument('--version', help='Version string (e.g., v0.4.0)')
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
    version = args.version
    if not version:
        # Try to get from git tag
        result = run_command(['git', 'describe', '--tags', '--always'], check=False, capture_output=True, text=True)
        if result.returncode == 0 and result.stdout:
            version = result.stdout.strip()
        else:
            from datetime import datetime
            commit_result = run_command(['git', 'rev-parse', '--short', 'HEAD'], check=False, capture_output=True, text=True)
            commit = commit_result.stdout.strip() if commit_result.stdout else "unknown"
            version = f"v0.4.0-dev.{datetime.now().strftime('%Y.%m.%d')}.{commit}"
    
    # Ensure version starts with v
    if not version.startswith('v'):
        version = f"v{version}"
    
    print(f"Building StockSense {version}")
    
    # Update version
    if not update_version(version):
        print("Warning: Could not update version in settings.py")
    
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
    print(f"Executable: dist/StockSense/StockSense.exe")
    print(f"Archive: StockSense-{version}-windows-x64.zip")


if __name__ == '__main__':
    main()