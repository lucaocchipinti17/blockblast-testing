import cv2
import numpy as np
from screen_geometry import reference_frame
from client.vision.piece_bank_detector import PieceBankDetector, PieceBankDetectorConfig


def read_board(frame):
    """Sample a 5x5 interior lattice per cell. -1 indicates ambiguous evidence."""
    frame = reference_frame(frame)
    offsets = np.arange(-24, 25, 12)
    centers = 130 * np.arange(8)[:, None] + offsets
    xs = np.rint(134.5 + centers).astype(int)
    ys = np.rint(699 + centers).astype(int)
    samples = frame[ys[:, None, :, None], xs[None, :, None, :]]
    bright = samples.max(axis=-1)
    dark = (bright >= 10) & (bright <= 55)
    colored = (bright >= 150) & (bright - samples.min(axis=-1) >= 40)
    grid = np.full((8, 8), -1, dtype=np.int8)
    grid[dark.mean(axis=(2, 3)) >= .95] = 0
    grid[colored.mean(axis=(2, 3)) >= .90] = 1
    return grid


def read_tray(frame):
    frame = reference_frame(frame)
    detector = PieceBankDetector(PieceBankDetectorConfig(
        bank_roi_norm_xyxy=(.045, .695, .955, .82),
        bank_roi_expand_norm_xy=(0, 0),
        expected_cell_px=57,
        cell_cluster_tol_px=24,
    ))
    for piece in detector.detect_piece_bank(frame).pieces:
        shape = "/".join("".join(map(str, row)) for row in piece.tight_matrix.astype(int))
        yield shape, piece.confidence
