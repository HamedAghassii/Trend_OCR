# classify_campaign_frames.py - Enhanced classifier for campaign folders
import cv2
import numpy as np
from pathlib import Path
import tensorflow as tf
import shutil
from datetime import datetime
import logging
import json
import sys
import io

# Set console encoding to UTF-8
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

print("=" * 60)
print("CAMPAIGN FRAME CLASSIFIER")
print("=" * 60)

# Setup logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)
log_file = log_dir / f"classification_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    handlers=[
        logging.FileHandler(log_file, encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Load model
print("\n[1] Loading model...")
model = tf.keras.models.load_model("frame_classifier_v1.h5")
print("   ✓ Model loaded!")

# Configuration
THRESHOLD = 0.65
BATCH_SIZE = 32
BASE_DIR = Path("E:/Trend/OCR Test/extracted_frames")

print(f"   ✓ Threshold: {THRESHOLD:.0%}")
print(f"   ✓ Batch size: {BATCH_SIZE}")
print(f"   ✓ Log file: {log_file}")

def detect_brightness_mode(img):
    """Detect if frame is from dark or light mode"""
    if img is None:
        return "unknown", 0
    
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mean_brightness = np.mean(gray)
    
    return ("dark" if mean_brightness < 100 else "light"), mean_brightness

def predict_frame_adjusted(frame_path):
    """Predict with brightness adjustment for dark mode"""
    # Workaround for Unicode path issue in OpenCV on Windows
    try:
        with open(frame_path, 'rb') as f:
            data = f.read()
            nparr = np.frombuffer(data, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    except Exception as e:
        logger.warning(f"Could not read {frame_path.name}: {e}")
        return None, 0, "unknown"

    if img is None:
        logger.warning(f"Could not decode {frame_path.name}")
        return None, 0, "unknown"
    
    # Check brightness
    mode, brightness = detect_brightness_mode(img)
    
    # Adjust if dark mode (since model trained on light mode)
    if mode == "dark" and brightness < 80:
        img = cv2.convertScaleAbs(img, alpha=1.5, beta=40)
        logger.debug(f"Adjusted dark frame: {frame_path.name}")
    
    img = cv2.resize(img, (224, 224))
    img = np.expand_dims(img, axis=0) / 255.0
    
    prediction = model.predict(img, verbose=0)[0][0]
    
    if prediction > THRESHOLD:
        return "GOOD", prediction, mode
    else:
        return "BAD", prediction, mode

def find_campaign_folders():
    """Find all campaign folders with subfolders containing frames"""
    campaigns = {}
    
    for campaign_dir in BASE_DIR.iterdir():
        if campaign_dir.is_dir():
            # Look for video folders (campaign_name_1, campaign_name_2, etc.)
            video_folders = []
            for subfolder in campaign_dir.iterdir():
                if subfolder.is_dir() and not subfolder.name in ['good', 'bad']:
                    # Check if it has frames
                    frames = list(subfolder.glob("frame_*.jpg"))
                    if frames:
                        video_folders.append((subfolder, len(frames)))
            
            if video_folders:
                campaigns[campaign_dir.name] = video_folders
    
    return campaigns

def process_video_folder(folder_path, frame_count):
    """Process frames in a video folder"""
    print(f"\n  Processing: {folder_path.name}")
    print(f"    Frames to analyze: {frame_count}")
    
    # Create good/bad folders
    good_folder = folder_path / "good"
    bad_folder = folder_path / "bad"
    
    # Check if already processed
    if good_folder.exists() or bad_folder.exists():
        print("    [WARNING] Already has good/bad folders!")
        print("    [AUTO] Skipping already processed folder")
        return None
        
        # Clear existing
        if good_folder.exists():
            shutil.rmtree(good_folder)
        if bad_folder.exists():
            shutil.rmtree(bad_folder)
    
    good_folder.mkdir(exist_ok=True)
    bad_folder.mkdir(exist_ok=True)
    
    # Process frames
    frames = list(folder_path.glob("frame_*.jpg"))
    good_count = 0
    bad_count = 0
    dark_count = 0
    light_count = 0
    
    for i, frame_path in enumerate(frames, 1):
        label, confidence, mode = predict_frame_adjusted(frame_path)
        
        if label:
            dest_folder = good_folder if label == "GOOD" else bad_folder
            # Keep original name but add mode suffix
            new_name = f"{frame_path.stem}_{mode}{frame_path.suffix}"
            dest_path = dest_folder / new_name

            # Workaround for Unicode path issue with shutil.copy2
            try:
                # Read the source file
                with open(frame_path, 'rb') as src:
                    data = src.read()
                # Write to destination
                with open(dest_path, 'wb') as dst:
                    dst.write(data)
            except Exception as e:
                logger.error(f"Failed to copy {frame_path.name} to {dest_folder.name}: {e}")
                continue
            
            if label == "GOOD":
                good_count += 1
            else:
                bad_count += 1
            
            if mode == "dark":
                dark_count += 1
            else:
                light_count += 1
        
        # Progress
        if i % 20 == 0 or i == len(frames):
            print(f"    Progress: {i}/{len(frames)} - Good:{good_count} Bad:{bad_count}", end='\r')
    
    print()  # New line after progress
    
    # Save summary
    summary = {
        "folder": folder_path.name,
        "total_frames": len(frames),
        "good_frames": good_count,
        "bad_frames": bad_count,
        "dark_frames": dark_count,
        "light_frames": light_count,
        "threshold": THRESHOLD,
        "processed_date": datetime.now().isoformat()
    }
    
    with open(folder_path / "classification_result.json", 'w') as f:
        json.dump(summary, f, indent=2)
    
    print(f"    ✓ Complete: Good={good_count}, Bad={bad_count} (Dark={dark_count}, Light={light_count})")
    
    return summary

# Main execution
if __name__ == "__main__":
    # Find campaigns
    campaigns = find_campaign_folders()
    
    if not campaigns:
        print("\n[ERROR] No campaign folders with frames found!")
        print(f"        Checked in: {BASE_DIR}")
        input("\nPress Enter to exit...")
        exit()
    
    # Display campaigns
    print(f"\n[2] Found {len(campaigns)} campaign(s):")
    print("-" * 40)
    
    campaign_list = list(campaigns.items())
    for i, (campaign_name, video_folders) in enumerate(campaign_list, 1):
        total_frames = sum(count for _, count in video_folders)
        print(f"{i}. {campaign_name} ({len(video_folders)} videos, {total_frames} total frames)")
    
    print("-" * 40)
    
    # Auto-select all campaigns for testing
    print("\n[AUTO] Selecting all campaigns for processing...")
    selected_campaigns = campaign_list
    
    # Process selected campaigns
    for campaign_name, video_folders in selected_campaigns:
        print(f"\n{'='*60}")
        print(f"PROCESSING CAMPAIGN: {campaign_name}")
        print(f"{'='*60}")
        
        all_results = []
        
        for folder_path, frame_count in video_folders:
            result = process_video_folder(folder_path, frame_count)
            if result:
                all_results.append(result)
        
        # Save campaign summary
        if all_results:
            campaign_summary = {
                "campaign": campaign_name,
                "processed_date": datetime.now().isoformat(),
                "total_videos": len(all_results),
                "total_good": sum(r["good_frames"] for r in all_results),
                "total_bad": sum(r["bad_frames"] for r in all_results),
                "total_dark": sum(r["dark_frames"] for r in all_results),
                "total_light": sum(r["light_frames"] for r in all_results),
                "video_results": all_results
            }
            
            summary_path = BASE_DIR / campaign_name / "campaign_classification_summary.json"
            with open(summary_path, 'w') as f:
                json.dump(campaign_summary, f, indent=2)
            
            print(f"\n✅ Campaign complete: {campaign_name}")
            print(f"   Total Good: {campaign_summary['total_good']}")
            print(f"   Total Bad: {campaign_summary['total_bad']}")
            print(f"   Summary: {summary_path}")
    
    print(f"\n{'='*60}")
    print("ALL PROCESSING COMPLETE")
    print(f"Log file: {log_file}")
    print("\n[DONE] Script completed.")