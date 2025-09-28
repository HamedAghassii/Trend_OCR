# extract_instagram_metrics_gemini.py
import base64
import json
import requests
from pathlib import Path
from datetime import datetime
import time
import logging
from typing import Dict, List, Optional, Tuple
import os

print("=" * 60)
print("INSTAGRAM METRICS EXTRACTOR - Gemini 2.5 Flash")
print("=" * 60)

# ===== CONFIGURATION =====
OPENROUTER_API_KEY = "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"  # <-- API KEY را اینجا قرار دهید

# Paths
INPUT_BASE_DIR = Path("E:/Trend/OCR Test/extracted_frames")
OUTPUT_BASE_DIR = Path("E:/Trend/OCR Test/Output Data")
OUTPUT_BASE_DIR.mkdir(exist_ok=True)

# API Settings
API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "google/gemini-2.5-flash-image-preview"  # نام دقیق مدل از OpenRouter
BATCH_SIZE = 5  # تعداد فریم در هر درخواست
DELAY_BETWEEN_REQUESTS = 3  # ثانیه
MAX_RETRIES = 5

# Setup logging
log_file = OUTPUT_BASE_DIR / f"extraction_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    handlers=[
        logging.FileHandler(log_file, encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ===== COMPLETE PROMPT =====
EXTRACTION_PROMPT = """
You are analyzing Instagram Insights screenshots from a screen recording. Multiple frames may show the same data with slight scrolling or UI changes.

CRITICAL INSTRUCTION: Among all the frames provided, identify which ones contain UNIQUE data and which are duplicates showing the same metrics.

## LANGUAGE HANDLING:
- Screenshots may be in Persian (فارسی) or English
- Persian numbers: ۰=0, ۱=1, ۲=2, ۳=3, ۴=4, ۵=5, ۶=6, ۷=7, ۸=8, ۹=9
- Number formats: K/هزار = thousand, M/میلیون = million

## METRICS TO EXTRACT:

### Persian → English mapping:
- بازدید/نمایش = views
- دنبال‌کننده/فالوور = followers  
- غیردنبال‌کننده = non_followers
- حساب‌های دیده شده/اکانت ریچ شده = accounts_reached
- تعاملات/اینتراکشن = interactions
- لایک/پسند = likes
- پاسخ/کامنت = replies
- اشتراک‌گذاری/شیر = shares
- کلیک لینک = links_clicks
- ضربه استیکر = sticker_taps
- پیمایش/ناوبری = navigation
- جلو/بعدی = forward
- استوری بعدی = next_story
- عقب/قبلی = back
- خروج = exited
- فعالیت پروفایل = profile_activity
- بازدید پروفایل = profile_visits
- لینک خارجی = external_link_taps
- دنبال کردن/فالو = follows

## OUTPUT FORMAT:
Return a JSON array where each element represents one frame:

[
  {
    "frame_index": 0,
    "is_duplicate": false,
    "duplicate_of_frame": null,
    "metrics": {
      "views": 1234,
      "followers": 567,
      "non_followers": 89,
      "accounts_reached": 656,
      "interactions": 45,
      "likes": 30,
      "replies": 10,
      "shares": 5,
      "links_clicks": null,
      "sticker_taps": null,
      "navigation": 23,
      "forward": 12,
      "next_story": 8,
      "back": 3,
      "exited": 15,
      "profile_activity": 7,
      "profile_visits": 5,
      "external_link_taps": 2,
      "follows": 3
    },
    "metadata": {
      "language": "fa",
      "date_range": "7 روز گذشته",
      "content_type": "story"
    }
  },
  {
    "frame_index": 1,
    "is_duplicate": true,
    "duplicate_of_frame": 0,
    "metrics": null,
    "metadata": null
  }
]

IMPORTANT:
- For duplicate frames, only provide frame_index, is_duplicate=true, and duplicate_of_frame
- Only extract full metrics from frames with NEW/UNIQUE data
- Return ONLY valid JSON, no additional text
"""

def load_processed_campaigns() -> Dict:
    """بارگذاری لیست کمپین‌های پردازش شده"""
    processed_file = OUTPUT_BASE_DIR / "processed_campaigns.json"
    if processed_file.exists():
        with open(processed_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"campaigns": [], "last_updated": None}

def save_processed_campaign(folder_path: str):
    """ذخیره کمپین پردازش شده"""
    processed = load_processed_campaigns()
    
    if folder_path not in processed["campaigns"]:
        processed["campaigns"].append(folder_path)
    processed["last_updated"] = datetime.now().isoformat()
    
    processed_file = OUTPUT_BASE_DIR / "processed_campaigns.json"
    with open(processed_file, 'w', encoding='utf-8') as f:
        json.dump(processed, f, indent=2, ensure_ascii=False)

def is_campaign_processed(folder_path: str) -> bool:
    """چک کردن آیا کمپین قبلاً پردازش شده"""
    processed = load_processed_campaigns()
    return folder_path in processed["campaigns"]

def encode_images_batch(image_paths: List[Path]) -> List[Tuple[str, str]]:
    """تبدیل دسته‌ای از تصاویر به base64"""
    encoded = []
    for path in image_paths:
        try:
            with open(path, "rb") as img_file:
                base64_str = base64.b64encode(img_file.read()).decode('utf-8')
                encoded.append((path.name, base64_str))
        except Exception as e:
            logger.error(f"Failed to encode {path}: {e}")
    return encoded

def call_gemini_api(encoded_images: List[Tuple[str, str]]) -> Optional[List[Dict]]:
    """ارسال دسته‌ای از تصاویر به Gemini"""
    
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    
    # ساخت محتوای پیام با چندین تصویر
    content = [{"type": "text", "text": EXTRACTION_PROMPT}]
    
    for i, (frame_name, base64_img) in enumerate(encoded_images):
        content.append({
            "type": "text",
            "text": f"\nFrame {i}: {frame_name}"
        })
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"}
        })
    
    data = {
        "model": MODEL,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.1,
        "max_tokens": 4000
    }
    
    for attempt in range(MAX_RETRIES):
        try:
            logger.info(f"Sending batch of {len(encoded_images)} images to API...")
            response = requests.post(API_URL, headers=headers, json=data, timeout=60)
            
            if response.status_code == 200:
                result = response.json()
                content = result['choices'][0]['message']['content']
                
                # پاک کردن markdown
                if "```json" in content:
                    content = content.split("```json")[1].split("```")[0]
                elif "```" in content:
                    content = content.split("```")[1].split("```")[0]
                
                return json.loads(content.strip())
                
            elif response.status_code == 429:
                wait_time = (attempt + 1) * 10
                logger.warning(f"Rate limited. Waiting {wait_time}s...")
                time.sleep(wait_time)
            else:
                logger.error(f"API error {response.status_code}: {response.text}")
                
        except Exception as e:
            logger.error(f"Attempt {attempt + 1} failed: {e}")
            if attempt < MAX_RETRIES - 1:
                time.sleep(5)
    
    return None

def process_good_folder(good_folder_path: Path) -> Dict:
    """پردازش فولدر good با حفظ ساختار"""
    
    # محاسبه مسیر نسبی از extracted_frames
    relative_path = good_folder_path.relative_to(INPUT_BASE_DIR)
    # حذف "good" از انتها برای ساختار خروجی
    output_relative = relative_path.parent
    
    print(f"\n{'='*50}")
    print(f"Processing: {relative_path}")
    
    # بررسی وضعیت پردازش قبلی
    folder_id = str(relative_path)
    if is_campaign_processed(folder_id):
        print(f"[SKIP] Already processed")
        logger.info(f"Skipping already processed: {folder_id}")
        return {"status": "skipped", "path": folder_id}
    
    # ایجاد مسیر خروجی با همان ساختار
    output_dir = OUTPUT_BASE_DIR / output_relative
    output_dir.mkdir(parents=True, exist_ok=True)
    
    api_responses_dir = output_dir / "api_responses"
    api_responses_dir.mkdir(exist_ok=True)
    
    # خواندن فریم‌ها
    frames = sorted(list(good_folder_path.glob("frame_*.jpg")))
    if not frames:
        logger.warning(f"No frames found in {good_folder_path}")
        return {"status": "no_frames"}
    
    print(f"Found {len(frames)} frames")
    
    # پردازش به صورت batch
    all_results = []
    unique_results = []
    
    for batch_start in range(0, len(frames), BATCH_SIZE):
        batch_end = min(batch_start + BATCH_SIZE, len(frames))
        batch_frames = frames[batch_start:batch_end]
        
        print(f"\nProcessing batch {batch_start//BATCH_SIZE + 1}: frames {batch_start}-{batch_end-1}")
        
        # Encode batch
        encoded_batch = encode_images_batch(batch_frames)
        if not encoded_batch:
            continue
        
        # Call API
        batch_results = call_gemini_api(encoded_batch)
        
        if batch_results:
            # ذخیره پاسخ خام
            batch_response_file = api_responses_dir / f"batch_{batch_start:04d}_response.json"
            with open(batch_response_file, 'w', encoding='utf-8') as f:
                json.dump(batch_results, f, indent=2, ensure_ascii=False)
            
            # پردازش نتایج
            for result in batch_results:
                if result.get("frame_index") is not None and result["frame_index"] < len(batch_frames):
                    result["actual_frame"] = batch_frames[result["frame_index"]].name
                all_results.append(result)
                
                if not result.get("is_duplicate", False):
                    unique_results.append(result)
        
        # تأخیر بین درخواست‌ها
        time.sleep(DELAY_BETWEEN_REQUESTS)
    
    # ذخیره نتایج نهایی
    final_metrics = {
        "source_path": str(relative_path),
        "extraction_date": datetime.now().isoformat(),
        "total_frames": len(frames),
        "unique_frames": len(unique_results),
        "duplicate_frames": len(all_results) - len(unique_results),
        "all_frames_data": all_results,
        "unique_metrics": unique_results,
        "summary": aggregate_metrics(unique_results)
    }
    
    # ذخیره JSON اصلی
    metrics_file = output_dir / "instagram_metrics.json"
    with open(metrics_file, 'w', encoding='utf-8') as f:
        json.dump(final_metrics, f, indent=2, ensure_ascii=False)
    
    # ذخیره لاگ پردازش
    log_file = output_dir / "processing_log.txt"
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write(f"Processed: {datetime.now()}\n")
        f.write(f"Source: {relative_path}\n")
        f.write(f"Total frames: {len(frames)}\n")
        f.write(f"Unique data: {len(unique_results)}\n")
        f.write(f"Duplicates: {len(all_results) - len(unique_results)}\n")
    
    # ثبت به عنوان پردازش شده
    save_processed_campaign(folder_id)
    
    print(f"\n✓ Saved to: {output_dir}")
    print(f"  Unique metrics: {len(unique_results)}")
    print(f"  Duplicates removed: {len(all_results) - len(unique_results)}")
    
    return final_metrics

def aggregate_metrics(unique_results: List[Dict]) -> Dict:
    """تجمیع متریک‌ها"""
    if not unique_results:
        return {}
    
    summary = {}
    metric_names = [
        "views", "followers", "non_followers", "accounts_reached",
        "interactions", "likes", "replies", "shares", "follows",
        "profile_visits"
    ]
    
    for metric in metric_names:
        values = []
        for result in unique_results:
            if result.get("metrics") and result["metrics"].get(metric) is not None:
                values.append(result["metrics"][metric])
        
        if values:
            summary[metric] = {
                "max": max(values),
                "min": min(values),
                "avg": sum(values) / len(values),
                "last": values[-1]
            }
    
    return summary

def find_all_good_folders() -> List[Path]:
    """یافتن تمام فولدرهای good در هر عمق و لایه‌ای"""
    good_folders = []
    
    print("\n[SCANNING] Looking for 'good' folders...")
    
    # جستجوی بازگشتی برای همه فولدرهای با نام "good"
    for good_folder in INPUT_BASE_DIR.rglob("good"):
        if good_folder.is_dir():
            # بررسی که فریم داشته باشه
            frames = list(good_folder.glob("frame_*.jpg"))
            if frames:
                good_folders.append(good_folder)
                # نمایش مسیر نسبی برای خوانایی بهتر
                rel_path = good_folder.relative_to(INPUT_BASE_DIR)
                print(f"  ✓ Found: {rel_path} ({len(frames)} frames)")
    
    return sorted(good_folders)  # مرتب‌سازی برای پردازش منظم

# ===== MAIN EXECUTION =====
if __name__ == "__main__":
    
    if OPENROUTER_API_KEY == "YOUR_API_KEY_HERE":
        print("\n[ERROR] Please set your OpenRouter API key!")
        print("1. Go to: https://openrouter.ai/keys")
        print("2. Create an API key")
        print("3. Replace YOUR_API_KEY_HERE in the code")
        exit(1)
    
    print(f"\n[CONFIGURATION]")
    print(f"  Model: {MODEL}")
    print(f"  Batch size: {BATCH_SIZE} frames")
    print(f"  Input base: {INPUT_BASE_DIR}")
    print(f"  Output base: {OUTPUT_BASE_DIR}")
    print(f"  Log: {log_file}")
    
    # یافتن همه فولدرهای good در هر عمقی
    good_folders = find_all_good_folders()
    
    if not good_folders:
        print("\n[ERROR] No 'good' folders with frames found!")
        print(f"  Searched in: {INPUT_BASE_DIR}")
        exit(1)
    
    print(f"\n[READY] Found {len(good_folders)} folder(s) to process")
    
    # نمایش خلاصه
    total_frames = sum(len(list(f.glob("frame_*.jpg"))) for f in good_folders)
    print(f"  Total frames to process: {total_frames}")
    
    confirm = input("\nProceed? (y/n): ")
    if confirm.lower() != 'y':
        print("Cancelled.")
        exit()
    
    # پردازش هر فولدر
    results = []
    
    for idx, good_folder in enumerate(good_folders, 1):
        print(f"\n[{idx}/{len(good_folders)}]")
        
        try:
            result = process_good_folder(good_folder)
            results.append(result)
            
        except KeyboardInterrupt:
            print("\n\n[INTERRUPTED] Saving progress...")
            break
        except Exception as e:
            logger.error(f"Failed to process {good_folder}: {e}")
            continue
    
    # خلاصه نهایی
    processed = len([r for r in results if r.get('status') != 'skipped'])
    skipped = len([r for r in results if r.get('status') == 'skipped'])
    
    print(f"\n{'='*60}")
    print(f"[COMPLETE]")
    print(f"  Processed: {processed} folders")
    print(f"  Skipped: {skipped} folders")
    print(f"  Results saved in: {OUTPUT_BASE_DIR}")
    print(f"  Log file: {log_file}")
    
    # ذخیره خلاصه کلی
    summary_file = OUTPUT_BASE_DIR / f"final_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(summary_file, 'w', encoding='utf-8') as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "total_folders": len(good_folders),
            "processed": processed,
            "skipped": skipped,
            "results": results
        }, f, indent=2, ensure_ascii=False)
    
    print(f"  Summary: {summary_file}")