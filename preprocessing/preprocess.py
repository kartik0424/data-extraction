"""
Module 2 — Image Preprocessing

Cleans up scanned images to improve OCR accuracy.
Pipeline: grayscale → deskew → denoise → contrast (CLAHE) → binarize → crop

Each step is fault-tolerant — if one fails, it logs a warning and
passes the image through unchanged.

Input:  Path to a raw page image + doc_id + page number
Output: Path to the cleaned image
"""

import logging
import math
from pathlib import Path

import cv2
import numpy as np

import config

logger = logging.getLogger(__name__)


def _to_grayscale(img: np.ndarray) -> np.ndarray:
    """Convert to grayscale if needed."""
    if len(img.shape) == 3:
        return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return img


def _deskew(img: np.ndarray) -> np.ndarray:
    """
    Detect and correct skew angle using minAreaRect on detected contours.
    Only corrects angles within ±15° to avoid flipping.
    """
    # Threshold to find text regions
    thresh = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]

    # Find coordinates of all non-zero pixels
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 100:
        logger.warning("Deskew: too few non-zero pixels, skipping")
        return img

    # Get the minimum area rectangle
    angle = cv2.minAreaRect(coords)[-1]

    # Normalize angle: minAreaRect returns angles in [-90, 0)
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle

    # Only correct if the skew is meaningful but not too extreme
    if abs(angle) < 0.5:
        logger.info(f"Deskew: angle {angle:.2f}° is negligible, skipping")
        return img
    if abs(angle) > 15:
        logger.warning(f"Deskew: angle {angle:.2f}° too extreme, skipping")
        return img

    logger.info(f"Deskew: correcting {angle:.2f}°")

    # Rotate
    h, w = img.shape[:2]
    center = (w // 2, h // 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(
        img, matrix, (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return rotated


def _denoise(img: np.ndarray) -> np.ndarray:
    """Remove speckles and noise using non-local means denoising."""
    # h=10 is the filter strength — higher removes more noise but blurs text
    return cv2.fastNlMeansDenoising(img, h=10, templateWindowSize=7, searchWindowSize=21)


def _enhance_contrast(img: np.ndarray) -> np.ndarray:
    """
    Apply CLAHE (Contrast Limited Adaptive Histogram Equalization)
    to improve contrast on faded documents.
    """
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(img)


def _binarize(img: np.ndarray) -> np.ndarray:
    """
    Adaptive thresholding — handles uneven lighting/fading across the page.
    Returns a clean black-on-white binary image.
    """
    binary = cv2.adaptiveThreshold(
        img,
        maxValue=255,
        adaptiveMethod=cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        thresholdType=cv2.THRESH_BINARY,
        blockSize=31,  # Size of local neighborhood
        C=10,          # Constant subtracted from mean
    )
    return binary


def _crop_border(img: np.ndarray) -> np.ndarray:
    """
    Crop to document boundary by finding the largest contour.
    Useful when scans have dark borders or visible scanner bed.
    """
    # Invert for contour detection (need white objects on black background)
    inverted = cv2.bitwise_not(img)
    contours, _ = cv2.findContours(inverted, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    if not contours:
        logger.warning("Crop: no contours found, skipping")
        return img

    # Find the largest contour by area
    largest = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(largest)
    img_area = img.shape[0] * img.shape[1]

    # Only crop if the largest contour is substantial (>50% of image)
    # and not the entire image (>98%)
    if area < img_area * 0.5:
        logger.info("Crop: largest contour too small, likely not document boundary")
        return img
    if area > img_area * 0.98:
        logger.info("Crop: largest contour is nearly full image, no crop needed")
        return img

    x, y, w, h = cv2.boundingRect(largest)

    # Add a small padding
    pad = 10
    x = max(0, x - pad)
    y = max(0, y - pad)
    w = min(img.shape[1] - x, w + 2 * pad)
    h = min(img.shape[0] - y, h + 2 * pad)

    cropped = img[y:y + h, x:x + w]
    logger.info(f"Crop: {img.shape} → {cropped.shape}")
    return cropped


def _save_comparison(original: np.ndarray, processed: np.ndarray, save_path: Path):
    """
    Save a side-by-side comparison image for debugging/tuning.
    Resizes both to same height before concatenating.
    """
    h1, w1 = original.shape[:2]
    h2, w2 = processed.shape[:2]

    # Resize to same height
    target_h = min(h1, h2, 1000)  # Cap at 1000px for reasonable file size
    scale1 = target_h / h1
    scale2 = target_h / h2

    orig_resized = cv2.resize(original, (int(w1 * scale1), target_h))
    proc_resized = cv2.resize(processed, (int(w2 * scale2), target_h))

    # Add a separator line
    separator = np.full((target_h, 3), 128, dtype=np.uint8)

    comparison = np.hstack([orig_resized, separator, proc_resized])
    cv2.imwrite(str(save_path), comparison)
    logger.info(f"Saved comparison image: {save_path}")


def preprocess_image(image_path: str, doc_id: str, page_num: int) -> str:
    """
    Main preprocessing entry point.

    Runs the full cleanup pipeline on a single page image.

    Args:
        image_path: Path to the raw page image
        doc_id:     Document identifier
        page_num:   Page number (1-indexed)

    Returns:
        Path to the cleaned image (str)
    """
    logger.info(f"Preprocessing: {doc_id} page {page_num}")

    # Load image
    img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Cannot read image: {image_path}")

    # Keep original for comparison
    original_gray = _to_grayscale(img)

    # Run pipeline — each step wrapped in try/except for fault tolerance
    processed = original_gray.copy()

    steps = [
        ("grayscale", lambda x: x),  # Already grayscale from above
        ("deskew", _deskew),
        ("denoise", _denoise),
        ("contrast", _enhance_contrast),
        ("binarize", _binarize),
        ("crop", _crop_border),
    ]

    for step_name, step_fn in steps:
        try:
            processed = step_fn(processed)
            logger.info(f"  ✓ {step_name}")
        except Exception as e:
            logger.warning(f"  ✗ {step_name} failed: {e} — continuing with previous result")

    # Save cleaned image
    output_dir = config.DATA_PREPROCESSED_DIR / doc_id
    output_dir.mkdir(parents=True, exist_ok=True)

    clean_path = output_dir / f"page_{page_num:03d}_clean.png"
    cv2.imwrite(str(clean_path), processed)
    logger.info(f"Saved cleaned image: {clean_path}")

    # Save comparison image for debugging
    comparison_path = output_dir / f"page_{page_num:03d}_comparison.png"
    try:
        _save_comparison(original_gray, processed, comparison_path)
    except Exception as e:
        logger.warning(f"Failed to save comparison: {e}")

    return str(clean_path)
