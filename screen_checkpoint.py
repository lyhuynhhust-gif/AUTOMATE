"""
Screen Checkpoint — Advanced screen verification with stability detection.
"""
import time
import base64
import io
import logging
import numpy as np
from PIL import ImageGrab, Image

logging.basicConfig(level=logging.INFO)


def capture_region(region):
    """Capture a screen region. region = (x1, y1, x2, y2)."""
    screenshot = ImageGrab.grab(bbox=region)
    return screenshot


def image_to_base64(img):
    """Convert PIL Image to base64 string."""
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def base64_to_image(b64_str):
    """Convert base64 string back to PIL Image."""
    data = base64.b64decode(b64_str)
    return Image.open(io.BytesIO(data))


def compare_images(img1, img2):
    """
    Advanced Block-based Comparison (Average Similarity).
    Uses Grayscale to ignore color noise.
    """
    if img1.size != img2.size:
        img2 = img2.resize(img1.size)

    # Convert to Grayscale for better stability
    arr1 = np.array(img1.convert('L'), dtype=np.float32)
    arr2 = np.array(img2.convert('L'), dtype=np.float32)

    # 1. Handle small regions directly
    h, w = arr1.shape
    if w < 16 or h < 16:
        diff = np.abs(arr1 - arr2)
        # Tolerance of 20 units for minor rendering shifts
        match_mask = diff <= 20
        return np.mean(match_mask)

    # 2. Block-based average similarity
    block_size = 8
    block_sims = []
    
    for y in range(0, h - block_size + 1, block_size):
        for x in range(0, w - block_size + 1, block_size):
            b1 = arr1[y:y+block_size, x:x+block_size]
            b2 = arr2[y:y+block_size, x:x+block_size]
            
            diff = np.abs(b1 - b2)
            # If block is mostly the same (avg diff < 20), it's a match
            avg_diff = np.mean(diff)
            block_sim = max(0, 1.0 - (avg_diff / 50.0)) # Scaled tolerance
            block_sims.append(block_sim)

    if not block_sims:
        return 0.0
        
    return np.mean(block_sims)


def detect_screen_activity(region, timeout=15, stability_required=2.5):
    """
    Wait until the screen region stops changing (stabilizes).
    Useful for waiting for YMS loading spinners to finish.
    """
    logging.info(f"⏳ Waiting for screen stability (target: {stability_required}s)...")
    start_time = time.time()
    last_img = np.array(capture_region(region).convert('L'))
    
    stable_start = time.time()
    change_threshold = 0.008 # 0.8% change allowed for "static"
    
    while time.time() - start_time < timeout:
        time.sleep(0.3)
        current_img = np.array(capture_region(region).convert('L'))
        
        # Compare to last frame
        diff = np.abs(current_img.astype(np.int16) - last_img.astype(np.int16))
        change_rate = np.mean(diff > 15) # Pixels with > 15 units change
        
        if change_rate > change_threshold:
            # Screen is moving
            stable_start = time.time()
            logging.info(f"  ... UI Activity detected ({change_rate:.1%})")
        else:
            # Screen is potentially stable
            elapsed_stable = time.time() - stable_start
            if elapsed_stable >= stability_required:
                logging.info(f"✅ Screen stabilized for {elapsed_stable:.1f}s.")
                return True
        
        last_img = current_img

    logging.warning("⚠ Stability timeout reached.")
    return False


def verify_checkpoint(expected_b64, region, threshold=0.85, timeout=60):
    """
    1. Wait for screen to stop moving.
    2. Wait for image to match expected state.
    """
    expected_img = base64_to_image(expected_b64)
    
    # Phase 1: Wait for stability (max 15s)
    detect_screen_activity(region, timeout=15)
    
    # Phase 2: Wait for match
    start_time = time.time()
    best_sim = 0.0
    
    while time.time() - start_time < timeout:
        current_img = capture_region(region)
        similarity = compare_images(expected_img, current_img)
        best_sim = max(best_sim, similarity)

        if similarity >= threshold:
            logging.info(f"✅ Checkpoint PASSED (similarity: {similarity:.2%})")
            return True, similarity, "Checkpoint passed"

        time.sleep(0.5)

    logging.warning(f"❌ Checkpoint FAILED (best similarity: {best_sim:.2%})")
    return False, best_sim, "Không giống action record"


def verify_disappearance(reference_img_data, region, threshold=0.7, timeout=60, log_callback=None):
    if isinstance(reference_img_data, str):
        reference_img = base64_to_image(reference_img_data)
    else:
        reference_img = reference_img_data

    logging.info(f"⏳ Loading Check: Waiting for appearance in {region}...")
    start_time = time.time()
    appeared = False
    
    # Phase 1: Wait for appearance (max 10s)
    while time.time() - start_time < 10:
        current_img = capture_region(region)
        similarity = compare_images(reference_img, current_img)
        if similarity >= 0.8: # High similarity means it's definitely there
            appeared = True
            msg = f"✨ Indicator APPEARED (sim: {similarity:.2%}). Waiting for disappearance..."
            logging.info(msg)
            if log_callback: log_callback(msg)
            break
        time.sleep(0.3)
    
    if not appeared:
        logging.info("  ℹ Indicator did not appear within 5s. Proceeding as if already finished.")
        return True, 0.0, "Indicator never appeared"

    # Phase 2: Wait for disappearance
    logging.info(f"⏳ Loading Check: Waiting for disappearance (timeout: {timeout}s)...")
    phase2_start = time.time()
    last_sim = 1.0
    
    while time.time() - phase2_start < timeout:
        current_img = capture_region(region)
        similarity = compare_images(reference_img, current_img)
        last_sim = similarity

        mode_msg = f"⏳ Waiting for disappearance... (Current: {similarity:.1%} / Target: < {threshold:.1%})"
        if log_callback: log_callback(mode_msg)

        # If similarity is low, it means the loading indicator is gone
        if similarity < threshold:
            logging.info(f"✅ Disappeared! (similarity: {similarity:.2%})")
            return True, similarity, "Indicator disappeared"

        time.sleep(0.5)

    logging.warning(f"❌ Disappearance FAILED (still visible, similarity: {last_sim:.2%})")
    return False, last_sim, f"Vẫn đang loading (Sim: {last_sim:.1%})"
