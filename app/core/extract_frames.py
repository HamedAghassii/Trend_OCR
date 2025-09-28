# extract_from_campaigns_v2.py - Enhanced with cache clearing and image handling
import zipfile
import cv2
import os
from pathlib import Path
import logging
from datetime import datetime
import json
import traceback
import tempfile
import shutil
import subprocess
from enum import Enum
import sys

# Set console encoding to UTF-8
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

print("=" * 60)
print("CAMPAIGN FRAME EXTRACTOR v2.0")
print("=" * 60)

# Video status enum
class ProcessStatus(Enum):
    PENDING = "[  ] PENDING"
    EXTRACTING = "[>>] EXTRACTING"
    COPYING_IMAGES = "[📷] COPYING IMAGES"
    COMPRESSING = "[CP] COMPRESSING"
    PROCESSING = "[->] PROCESSING"
    COMPLETED = "[OK] COMPLETED"
    ERROR = "[!!] ERROR"
    SKIPPED = "[--] SKIPPED"

# Configuration
INPUT_DIR = Path("E:/Trend/OCR Test/video_input")
OUTPUT_BASE = Path("E:/Trend/OCR Test/extracted_frames")
CACHE_DIR = Path("cache")
CACHE_DIR.mkdir(exist_ok=True)

# Setup logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)

# Archive old logs if they exist
old_logs = list(log_dir.glob("extraction_*.log"))
if old_logs and len(old_logs) > 10:  # Keep only last 10 logs
    for old_log in sorted(old_logs)[:-10]:
        old_log.unlink()
        print(f"  Archived old log: {old_log.name}")

log_file = log_dir / f"extraction_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s | %(levelname)-8s | %(funcName)s | %(message)s',
    handlers=[
        logging.FileHandler(log_file, encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def clear_all_cache():
    """Clear all cache files at startup"""
    print("\n[CACHE MANAGEMENT]")
    cache_files = list(CACHE_DIR.glob("*_extraction_state.json"))
    
    if cache_files:
        print(f"  Found {len(cache_files)} cache file(s)")
        for cache_file in cache_files:
            try:
                # First, let's check what's in it for debugging
                with open(cache_file, 'r', encoding='utf-8') as f:
                    state = json.load(f)
                    logger.info(f"Cache {cache_file.name}: {len(state.get('processed', []))} processed, {len(state.get('failed', {}))} failed")
                
                # Now delete it
                cache_file.unlink()
                print(f"  ✓ Cleared: {cache_file.name}")
                logger.info(f"Cleared cache: {cache_file.name}")
            except Exception as e:
                print(f"  ✗ Failed to clear {cache_file.name}: {e}")
                logger.error(f"Failed to clear cache {cache_file.name}: {e}")
    else:
        print("  No cache files found - starting fresh")
        logger.info("No cache files to clear")

def debug_campaign_status():
    """Debug function to check actual vs expected extraction"""
    print("\n[DEBUG CHECK]")
    print("-" * 50)
    
    # Check all campaigns in output
    for campaign_folder in OUTPUT_BASE.iterdir():
        if campaign_folder.is_dir():
            video_folders = list(campaign_folder.glob("*_[0-9]*/"))
            total_frames = 0
            total_images = 0
            
            for vf in video_folders:
                frames = list(vf.glob("frame_*.jpg"))
                images = list(vf.glob("image_*.jpg")) + list(vf.glob("image_*.png"))
                total_frames += len(frames)
                total_images += len(images)
            
            print(f"Campaign: {campaign_folder.name}")
            print(f"  Videos: {len(video_folders)}, Frames: {total_frames}, Images: {total_images}")
            
            # Check if summary exists
            summary_file = campaign_folder / "campaign_extraction_summary.json"
            if summary_file.exists():
                with open(summary_file, 'r', encoding='utf-8') as f:
                    summary = json.load(f)
                    print(f"  Summary says: {summary.get('total_videos', 0)} videos processed")
    print("-" * 50)

# Check ffmpeg availability
def check_ffmpeg():
    """Check if ffmpeg is installed"""
    try:
        result = subprocess.run(['ffmpeg', '-version'], 
                              capture_output=True, text=True)
        if result.returncode == 0:
            logger.info("ffmpeg found and ready")
            return True
    except FileNotFoundError:
        pass
    return False

HAS_FFMPEG = check_ffmpeg()

print(f"\n[SYSTEM CHECK]")
print(f"  Log file: {log_file}")
print(f"  FFmpeg: {'[OK] Available' if HAS_FFMPEG else '[X] Not found - will use OpenCV fallback'}")

# Clear cache at startup
clear_all_cache()

# Debug current status
debug_campaign_status()

def compress_video_ffmpeg(input_path, output_path, crf=28):
    """Compress video using ffmpeg with H.264"""
    try:
        # Get video duration for preview (first 30 seconds)
        probe_cmd = [
            'ffprobe', '-v', 'error',
            '-show_entries', 'format=duration',
            '-of', 'json', str(input_path)
        ]
        
        try:
            probe_result = subprocess.run(probe_cmd, capture_output=True, text=True)
            duration_info = json.loads(probe_result.stdout)
            total_duration = float(duration_info['format']['duration'])
            preview_duration = min(30, total_duration)
        except:
            preview_duration = 30
        
        cmd = [
            'ffmpeg', '-y',
            '-i', str(input_path),
            '-t', str(preview_duration),
            '-c:v', 'libx264',
            '-crf', str(crf),
            '-preset', 'fast',
            '-c:a', 'aac',
            '-b:a', '128k',
            '-movflags', '+faststart',
            str(output_path)
        ]
        
        logger.info(f"Compressing video with ffmpeg (CRF={crf}, duration={preview_duration}s)")
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            original_size = input_path.stat().st_size / (1024*1024)
            compressed_size = output_path.stat().st_size / (1024*1024)
            compression_ratio = (1 - compressed_size/original_size) * 100
            
            logger.info(f"Compression successful: {original_size:.1f}MB → {compressed_size:.1f}MB ({compression_ratio:.1f}% reduction)")
            return True
        else:
            logger.error(f"FFmpeg error: {result.stderr}")
            return False
            
    except Exception as e:
        logger.error(f"Compression failed: {str(e)}")
        return False

def compress_video_opencv(input_path, output_path):
    """Fallback: Compress video using OpenCV"""
    try:
        cap = cv2.VideoCapture(str(input_path))
        fps = cap.get(cv2.CAP_PROP_FPS)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        
        new_width = width // 2
        new_height = height // 2
        
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(str(output_path), fourcc, fps, (new_width, new_height))
        
        frame_count = 0
        max_frames = int(fps * 30)
        
        logger.info(f"Compressing with OpenCV (resolution: {new_width}x{new_height})")
        
        while frame_count < max_frames:
            ret, frame = cap.read()
            if not ret:
                break
            
            resized = cv2.resize(frame, (new_width, new_height))
            out.write(resized)
            frame_count += 1
        
        cap.release()
        out.release()
        
        logger.info(f"OpenCV compression completed: {frame_count} frames")
        return True
        
    except Exception as e:
        logger.error(f"OpenCV compression failed: {str(e)}")
        return False

def load_campaign_state(campaign_name):
    """Load recovery state (now mostly for debugging since we clear cache)"""
    state_file = CACHE_DIR / f"{campaign_name}_extraction_state.json"
    if state_file.exists():
        try:
            with open(state_file, 'r') as f:
                return json.load(f)
        except:
            pass
    return {"processed": [], "failed": {}}

def save_campaign_state(campaign_name, state):
    """Save recovery state"""
    state_file = CACHE_DIR / f"{campaign_name}_extraction_state.json"
    try:
        with open(state_file, 'w') as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        logger.error(f"Failed to save state: {e}")

def display_progress(campaign_name, video_statuses):
    """Display extraction progress"""
    os.system('cls' if os.name == 'nt' else 'clear')
    print("=" * 60)
    print("CAMPAIGN FRAME EXTRACTOR v2.0")
    print("=" * 60)
    print(f"\n[CAMPAIGN] {campaign_name}")
    print("-" * 50)
    
    for video_name, status, progress in video_statuses:
        display_name = video_name[:35] + "..." if len(video_name) > 35 else video_name
        if status in [ProcessStatus.EXTRACTING, ProcessStatus.COMPRESSING, ProcessStatus.PROCESSING, ProcessStatus.COPYING_IMAGES]:
            bar = "#" * int(progress * 20) + "-" * (20 - int(progress * 20))
            print(f"  {status.value} {display_name:40} [{bar}] {progress:.0%}")
        else:
            print(f"  {status.value} {display_name:40}")
    print("-" * 50)

def process_images_from_zip(zip_path, folder_name, file_index, campaign_name):
    """Process a folder containing images instead of videos"""
    output_folder = OUTPUT_BASE / campaign_name / f"{campaign_name}_{file_index}"
    
    try:
        output_folder.mkdir(parents=True, exist_ok=True)
        
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            # Extract all images from this folder
            with zipfile.ZipFile(zip_path, 'r') as zf:
                # Get all files in this folder
                folder_files = [f for f in zf.namelist() if f.startswith(folder_name)]
                image_files = [f for f in folder_files 
                              if f.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.tiff'))]
                
                logger.info(f"Found {len(image_files)} images in folder {folder_name}")
                
                saved_count = 0
                for img_file in image_files:
                    try:
                        # Extract image
                        zf.extract(img_file, temp_path)
                        extracted_img = temp_path / img_file
                        
                        # Copy to output folder with new name
                        img_name = Path(img_file).name
                        new_name = f"image_{saved_count:06d}_{img_name}"
                        dest_path = output_folder / new_name
                        
                        shutil.copy2(extracted_img, dest_path)
                        saved_count += 1
                        
                        if saved_count % 10 == 0:
                            print(f"    Copied {saved_count} images", end='\r')
                            
                    except Exception as e:
                        logger.error(f"Failed to copy image {img_file}: {e}")
                
                print(f"\n  [OK] Copied {saved_count} images")
                
                # Save metadata
                metadata = {
                    "type": "image_folder",
                    "original_folder": folder_name,
                    "folder_index": file_index,
                    "total_images": saved_count,
                    "extraction_date": datetime.now().isoformat()
                }
                
                with open(output_folder / "folder_metadata.json", 'w') as f:
                    json.dump(metadata, f, indent=2)
                
                return output_folder, "success", saved_count
                
    except Exception as e:
        logger.error(f"Error processing image folder {folder_name}: {str(e)}")
        return None, "error", 0

def process_video_from_zip(zip_path, video_name, video_index, campaign_state, campaign_name):
    """Extract frames from a single video with compression"""
    output_folder = OUTPUT_BASE / campaign_name / f"{campaign_name}_{video_index}"
    
    # Don't skip even if marked as processed - we cleared cache
    
    try:
        output_folder.mkdir(parents=True, exist_ok=True)
        
        # Clear any existing frames
        for old_frame in output_folder.glob("frame_*.jpg"):
            old_frame.unlink()
        
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            logger.info(f"Extracting {video_name} from zip")
            with zipfile.ZipFile(zip_path, 'r') as zf:
                zf.extract(video_name, temp_path)
            
            extracted_video = temp_path / video_name
            
            # Try compression
            compressed_name = f"{campaign_name}_{video_index}_reference.mp4"
            compressed_path = output_folder / compressed_name
            
            print(f"\n  Compressing video for reference...")
            if HAS_FFMPEG:
                compression_success = compress_video_ffmpeg(extracted_video, compressed_path)
            else:
                compression_success = compress_video_opencv(extracted_video, compressed_path)
            
            if not compression_success:
                logger.warning("Compression failed, continuing without reference video")
                print("  [WARNING] Compression failed, continuing without reference video")
            else:
                print(f"  [OK] Reference video saved: {compressed_name}")
            
            # Extract frames
            cap = cv2.VideoCapture(str(extracted_video))
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = cap.get(cv2.CAP_PROP_FPS)
            
            print(f"  Extracting frames (total: {total_frames})...")
            
            frame_count = 0
            saved_count = 0
            
            while True:
                ret, frame = cap.read()
                if not ret:
                    break

                # Save every 3rd frame
                if frame_count % 3 == 0:
                    if frame is not None and frame.size > 0:
                        frame_path = output_folder / f"frame_{frame_count:06d}.jpg"

                        try:
                            # Encode and save (workaround for Unicode paths)
                            success, encoded_img = cv2.imencode('.jpg', frame)
                            if success:
                                with open(frame_path, 'wb') as f:
                                    f.write(encoded_img.tobytes())
                                saved_count += 1
                            else:
                                logger.error(f"Failed to encode frame: {frame_path}")
                        except Exception as e:
                            logger.error(f"Failed to save frame {frame_path}: {str(e)}")
                    
                    if saved_count % 50 == 0:
                        progress = frame_count / total_frames if total_frames > 0 else 0
                        print(f"    Progress: {progress:.0%} ({saved_count} frames saved)", end='\r')
                
                frame_count += 1
            
            cap.release()
            
            # Save metadata
            metadata = {
                "type": "video",
                "original_video": video_name,
                "video_index": video_index,
                "total_frames": total_frames,
                "extracted_frames": saved_count,
                "fps": fps,
                "compressed_reference": compressed_name if compression_success else None,
                "extraction_date": datetime.now().isoformat()
            }
            
            with open(output_folder / "extraction_metadata.json", 'w') as f:
                json.dump(metadata, f, indent=2)
            
            print(f"\n  [OK] Extracted {saved_count} frames")
            
            # Mark as processed
            campaign_state["processed"].append(f"video_{video_index}")
            save_campaign_state(campaign_name, campaign_state)
            
            return output_folder, "success", saved_count
            
    except Exception as e:
        logger.error(f"Error processing {video_name}: {str(e)}")
        logger.error(traceback.format_exc())
        campaign_state["failed"][f"video_{video_index}"] = str(e)
        save_campaign_state(campaign_name, campaign_state)
        return None, "error", 0

def sanitize_filename(name):
    """Sanitize filename for Windows filesystem"""
    name = name.strip(' .')
    invalid_chars = '<>:"|?*'
    for char in invalid_chars:
        name = name.replace(char, '_')
    name = ''.join(char for char in name if ord(char) >= 32)
    return name

def process_campaign_zip(zip_path):
    """Process entire campaign zip"""
    campaign_name = sanitize_filename(zip_path.stem)
    
    print(f"\n{'='*60}")
    print(f"PROCESSING: {campaign_name}")
    print(f"Size: {zip_path.stat().st_size / (1024*1024):.1f} MB")
    
    # Load recovery state (should be empty after cache clear)
    campaign_state = load_campaign_state(campaign_name)
    
    # List contents of zip
    with zipfile.ZipFile(zip_path, 'r') as zf:
        all_files = zf.namelist()
        
        # Separate videos and images
        video_files = [f for f in all_files 
                      if f.lower().endswith(('.mp4', '.avi', '.mov', '.mkv'))
                      and not f.startswith('__MACOSX')]
        
        # Check for folders with images
        image_folders = set()
        for f in all_files:
            if f.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.tiff')) and '/' in f:
                folder = f.split('/')[0]
                if folder not in image_folders and not folder.startswith('__MACOSX'):
                    image_folders.add(folder)
        
        # Remove image folders that also have videos
        video_folders = set(v.split('/')[0] if '/' in v else '' for v in video_files)
        image_only_folders = image_folders - video_folders
    
    print(f"Found: {len(video_files)} videos, {len(image_only_folders)} image folders")
    
    # Initialize status display
    all_items = video_files + list(image_only_folders)
    video_statuses = []
    
    for idx, item in enumerate(all_items, 1):
        video_statuses.append([item, ProcessStatus.PENDING, 0])
    
    display_progress(campaign_name, video_statuses)
    
    # Process each item
    results = []
    
    # Process videos first
    for idx, video_name in enumerate(video_files, 1):
        print(f"\n[VIDEO {idx}/{len(video_files)}] {video_name}")
        
        video_statuses[idx-1][1] = ProcessStatus.EXTRACTING
        display_progress(campaign_name, video_statuses)
        
        output_folder, status, frame_count = process_video_from_zip(
            zip_path, video_name, idx, campaign_state, campaign_name
        )
        
        if status == "success":
            video_statuses[idx-1][1] = ProcessStatus.COMPLETED
            video_statuses[idx-1][2] = 1.0
        else:
            video_statuses[idx-1][1] = ProcessStatus.ERROR
        
        display_progress(campaign_name, video_statuses)
        
        results.append({
            "type": "video",
            "name": video_name,
            "status": status,
            "frames": frame_count,
            "output": str(output_folder) if output_folder else None
        })
    
    # Process image folders
    folder_index_start = len(video_files) + 1
    for idx, folder_name in enumerate(image_only_folders, folder_index_start):
        print(f"\n[IMAGE FOLDER {idx-len(video_files)}/{len(image_only_folders)}] {folder_name}")
        
        status_idx = idx - 1
        video_statuses[status_idx][1] = ProcessStatus.COPYING_IMAGES
        display_progress(campaign_name, video_statuses)
        
        output_folder, status, image_count = process_images_from_zip(
            zip_path, folder_name, idx, campaign_name
        )
        
        if status == "success":
            video_statuses[status_idx][1] = ProcessStatus.COMPLETED
            video_statuses[status_idx][2] = 1.0
        else:
            video_statuses[status_idx][1] = ProcessStatus.ERROR
        
        display_progress(campaign_name, video_statuses)
        
        results.append({
            "type": "image_folder",
            "name": folder_name,
            "status": status,
            "images": image_count,
            "output": str(output_folder) if output_folder else None
        })
    
    # Save campaign summary
    summary_path = OUTPUT_BASE / campaign_name / "campaign_extraction_summary.json"
    summary_path.parent.mkdir(exist_ok=True)
    
    with open(summary_path, 'w') as f:
        json.dump({
            "campaign": campaign_name,
            "processed_date": datetime.now().isoformat(),
            "total_videos": len(video_files),
            "total_image_folders": len(image_only_folders),
            "successful": len([r for r in results if r["status"] == "success"]),
            "results": results
        }, f, indent=2)
    
    print(f"\n{'='*60}")
    print(f"[COMPLETE] Campaign extraction complete: {campaign_name}")
    print(f"   Videos: {len(video_files)}")
    print(f"   Image folders: {len(image_only_folders)}")
    print(f"   Output: {OUTPUT_BASE / campaign_name}")
    print(f"   Summary: {summary_path}")
    
    return results

# Main execution
if __name__ == "__main__":
    try:
        # Find zip files
        zip_files = list(INPUT_DIR.glob("*.zip"))
        
        if not zip_files:
            print(f"\n[ERROR] No ZIP files found in {INPUT_DIR}")
            logger.error("No zip files found")
            print("\n[DONE] Script completed.")
            exit()
        
        print(f"\n[FOUND] {len(zip_files)} campaign(s):")
        for zf in zip_files:
            size_mb = zf.stat().st_size / (1024*1024)
            print(f"  [ZIP] {zf.name} ({size_mb:.1f} MB)")
        
        # Process each campaign
        for zip_file in zip_files:
            try:
                process_campaign_zip(zip_file)
            except Exception as e:
                logger.critical(f"Failed to process {zip_file.name}: {e}")
                logger.critical(traceback.format_exc())
                print(f"\n[ERROR] Campaign failed: {zip_file.name}")
                print("[INFO] Continuing with next campaign...")
        
        # Final debug check
        print("\n" + "="*60)
        print("FINAL STATUS CHECK")
        debug_campaign_status()
        
        print(f"\n{'='*60}")
        print("ALL CAMPAIGNS PROCESSED")
        print(f"Output directory: {OUTPUT_BASE}")
        print(f"Log file: {log_file}")
        
    except KeyboardInterrupt:
        print("\n\n[INTERRUPTED] Progress saved")
        logger.info("User interrupted")
    except Exception as e:
        logger.critical(f"Fatal error: {str(e)}")
        logger.critical(traceback.format_exc())
        print(f"\n[FATAL ERROR] {str(e)}")
    
    print("\n[DONE] Script completed.")