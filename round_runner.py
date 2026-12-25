import asyncio
import json
import time
import tkinter as tk
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from pathlib import Path

import cv2
import numpy as np
from pymobiledevice3.exceptions import (
    ConnectionFailedError, ConnectionTerminatedError, DeviceNotFoundError, NoDeviceConnectedError,
)
from pymobiledevice3.remote.core_device.hid_service import (
    DIGITIZER_EVENT_END, DIGITIZER_EVENT_POSITION, DIGITIZER_EVENT_START,
)
from pymobiledevice3.remote.core_device.screen_capture_service import ScreenCaptureService

from phone import (DeviceInfoService, ExperimentError, MissingUSBDevice, IndigoHIDService, UserspaceRsdTunnel,
                   discover, geometry, inspect_device)

from client.core.types import GameState, RoundInput
from client.engine.interface import HeuristicSolver
from client.engine.model import HeuristicAgent
from client.planner.service import PlanningService
from detection import read_board, read_tray
from screen_geometry import REFERENCE_WIDTH, reference_frame, touch_fraction


class Pause(Exception):
    """A condition that requires operator review."""


class PlacementFailed(Pause):
    """The touch ended but the placement needs a fresh observation."""


def cells(frame, size):
    frame = reference_frame(frame)
    mask = cv2.inRange(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV), (0, 36, 140), (180, 255, 255))
    stats = cv2.connectedComponentsWithStats(mask)[2]
    return np.array([(x + w / 2, y + h / 2) for x, y, w, h, area in stats
                     if abs(w - size) <= 6 and abs(h - size) <= 6 and area > .75 * w * h],
                    dtype=float).reshape(-1, 2)


TRAY_CENTERS = ((231.5, 1932.), (589.5, 1932.), (947.5, 1932.))
BOARD_PITCH = 130.
LIFT_PITCH = 129.
LIFT_CENTER_Y = 1691.5
RELEASE_TOLERANCE = 19.
# Per reference pixel, fitted separately on both axes.
MOVEMENT_CURVATURE = 0.000243

# Initial drag correction in board cells. Positive X moves right, positive Y down.
HORIZONTAL_OFFSET = 0.0
VERTICAL_OFFSET = 0.0
# Per-orientation additions (X, Y), keyed by the trimmed piece, top row first.
SHAPE_OFFSETS = {
    "XX/XO": (0.0, 0.0),
}


def drag_offset(move):
    cells = np.array(move.occupied_cells)
    rows, cols = (cells - cells.min(axis=0)).T
    shape = np.full((rows.max() + 1, cols.max() + 1), "O")
    shape[rows, cols] = "X"
    key = "/".join("".join(row) for row in shape)
    dx, dy = SHAPE_OFFSETS.get(key, (0.0, 0.0))
    return BOARD_PITCH * np.array([HORIZONTAL_OFFSET + dx, VERTICAL_OFFSET + dy])


def pickup(slot):
    return np.array(TRAY_CENTERS[slot])


def target_cells(move):
    return np.array([(134.5 + col * BOARD_PITCH, 699 + row * BOARD_PITCH)
                     for row, col in move.occupied_cells])


def footprint_geometry(move):
    """Align the trimmed bounding box, including empty corners of asymmetric pieces."""
    target = target_cells(move)
    center = (target.min(axis=0) + target.max(axis=0)) / 2
    offsets = (target - center) * LIFT_PITCH / BOARD_PITCH
    return center, offsets


def travel_steps(distance):
    """Shorten nearby moves while retaining the previous 28-step cap."""
    return int(np.clip(np.ceil(np.linalg.norm(distance) / 40), 8, 28))


def displacement(frame, move):
    """Fit a translation of the lifted shape, preserving blocks that overlap old cells."""
    frame = reference_frame(frame)
    destination, offsets = footprint_geometry(move)
    predicted = destination + offsets
    points = cells(frame, 123)
    old = np.argwhere(move.state_before.board)[:, ::-1] * BOARD_PITCH + [134.5, 699]
    if len(old):
        # Masking entire old squares cut holes in a piece crossing occupied cells.
        distances = np.linalg.norm(points[:, None] - old, axis=2)
        points = points[distances.min(axis=1) > 6]
    matches = []
    best_count = 0
    for point in points:
        for delta in point - predicted:
            if np.max(abs(delta)) > 2 * BOARD_PITCH:
                continue
            if any(np.max(abs(delta - other)) < 8 for other in matches):
                continue
            projected = predicted + delta
            visible = projected[(projected[:, 0] >= 62) & (projected[:, 0] <= frame.shape[1] - 62)]
            if len(visible) < max(1, best_count):
                continue
            distances = np.linalg.norm(visible[:, None] - points, axis=2)
            intact = distances.min(axis=1) <= 7
            if not intact.all():
                # One cell can merge with a neighboring occupied block. Require
                # intact anchors and independent evidence for the missing cell.
                if intact.sum() < 2 or (~intact).sum() != 1:
                    continue
                missing = visible[~intact][0]
                if not len(old):
                    continue
                x, y = np.rint(missing).astype(int)
                patch = frame[y-45:y+45, x-45:x+45]
                yy, xx = np.ogrid[y-45:y+45, x-45:x+45]
                fresh = np.ones((90, 90), dtype=bool)
                for ox, oy in old:
                    fresh &= (abs(xx - ox) > 65) | (abs(yy - oy) > 65)
                if fresh.mean() < .20 or patch.shape[:2] != fresh.shape:
                    continue
                patch = patch[fresh]
                bright = patch.max(axis=1)
                if np.mean((bright > 140) & (bright - patch.min(axis=1) > 35)) < .9:
                    continue
            # At screen edges a shifted subset can also match a straight bar.
            # Prefer the translation supported by the most visible cells.
            if len(visible) > best_count:
                matches.clear()
                best_count = len(visible)
            matched = points[distances.argmin(axis=1)]
            matches.append(np.median((matched - visible)[intact], axis=0) + delta)
    if len(matches) != 1:
        raise Pause(f"Found {len(matches)} matching lifted shapes near target")
    return matches[0]


@asynccontextmanager
async def connect(*, recover_capture=False):
    serial = await discover()
    if not await inspect_device(serial):
        raise Pause("Developer Mode and mounted image required")
    async with UserspaceRsdTunnel(serial=serial, autopair=False, remotepairing_fallback=False) as rsd:
        if rsd.udid != serial:
            raise Pause("USB device changed")
        async with AsyncExitStack() as services:
            async def open_services():
                info = await services.enter_async_context(DeviceInfoService(rsd))
                camera = await services.enter_async_context(ScreenCaptureService(rsd))
                return info, camera

            info, camera = await open_services()

            display = None

            async def capture():
                nonlocal info, camera, display
                for attempt in range(2):
                    try:
                        async with asyncio.timeout(4):
                            current_display = await geometry(info)
                            if display is not None and current_display != display:
                                raise Pause("Phone display changed during this session")
                            display = current_display
                            data = (await camera.capture_screenshot())["image"]
                        break
                    except (*USB_ERRORS, TimeoutError) as error:
                        if attempt:
                            event["retry_error"] = type(error).__name__
                            save_trace(event, TRACE_PATH.with_name("connection_events.jsonl"))
                            raise
                        if not recover_capture:
                            raise
                        # Only restart the read services. Never restart a gesture.
                        event = {"time": time.time(), "stage": "capture recovery",
                                 "error": type(error).__name__, "recovered": False}
                        try:
                            async with asyncio.timeout(3):
                                current = await discover()
                                event["same_usb_device"] = current == serial
                                if current != serial:
                                    raise Pause("USB device changed during capture")
                                with suppress(*USB_ERRORS):
                                    await services.aclose()
                                info, camera = await open_services()
                        except BaseException:
                            save_trace(event, TRACE_PATH.with_name("connection_events.jsonl"))
                            raise
                frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                try:
                    frame = reference_frame(frame, display)
                except ValueError as error:
                    raise Pause(str(error)) from error
                capture.native_size = display[:2]
                if attempt:
                    event["recovered"] = True
                    save_trace(event, TRACE_PATH.with_name("connection_events.jsonl"))
                return frame

            yield serial, rsd, capture


TRACE_PATH = Path(__file__).with_name("drag_calibration.jsonl")


def save_trace(trace, path=TRACE_PATH):
    try:
        with path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(trace) + "\n")
    except OSError:
        print("Could not save calibration measurements", flush=True)


USB_ERRORS = (MissingUSBDevice, NoDeviceConnectedError, DeviceNotFoundError,
              ConnectionTerminatedError, ConnectionFailedError, ConnectionError)


def failure_message(error):
    if isinstance(error, (ExperimentError, Pause)):
        return str(error)
    if isinstance(error, USB_ERRORS):
        return "Device connection lost. Reconnect and unlock the iPhone"
    if isinstance(error, TimeoutError):
        return "Timed out waiting for the device"
    return type(error).__name__


async def drag(hid, capture, move, origin, stop, trace):
    if getattr(capture, "native_size", None):
        trace["native_size"] = capture.native_size
    position = origin.copy()

    async def send(kind):
        await asyncio.wait_for(hid.send_digitizer(*touch_fraction(position), kind), 2)

    async def travel(end, steps):
        if not (20 < end[0] < REFERENCE_WIDTH - 20 and 100 < end[1] < 2300):
            raise Pause("Correction outside safe area")
        segment = {"steps": steps, "from": position.tolist(), "to": end.tolist()}
        trace["segments"].append(segment)
        started = time.monotonic()
        for point in np.linspace(position, end, steps + 1)[1:]:
            position[:] = point
            await send(DIGITIZER_EVENT_POSITION)
            await asyncio.sleep(.018)
        segment["duration_ms"] = round((time.monotonic() - started) * 1000, 1)

    aligned = False
    try:
        trace["stage"] = "touch down"
        await send(DIGITIZER_EVENT_START)
        await asyncio.sleep(.10)
        lifted = np.array([origin[0], LIFT_CENTER_Y])
        trace["lift_source"] = "calibrated"
        destination, _ = footprint_geometry(move)
        desired_motion = destination - lifted
        initial_gain = (1 + np.sqrt(1 + 4 * MOVEMENT_CURVATURE * abs(desired_motion))) / 2
        trace["movement_curvature"] = MOVEMENT_CURVATURE
        distance = desired_motion / initial_gain + drag_offset(move)
        trace.update(lifted=lifted.tolist(), target=destination.tolist(),
                     initial_gain=initial_gain.tolist())
        print(f"Slot {move.placement.piece_index + 1} · initial finger travel {distance} px", flush=True)
        if stop.is_set():
            raise Pause("Stopped by operator")
        trace["stage"] = "initial drag"
        await travel(origin + distance, travel_steps(distance))
        for attempt in range(3):
            await asyncio.sleep(.10)
            trace["stage"] = "alignment capture"
            frame = await capture()
            if stop.is_set():
                raise Pause("Stopped by operator")
            try:
                error = displacement(frame, move)
            except Pause as error_reading:
                trace["alignment_skipped"] = str(error_reading)
                aligned = True
                break
            trace["segments"][-1]["error"] = error.tolist()
            if stop.is_set():
                raise Pause("Stopped by operator")
            print(f"Alignment {attempt + 1} · error (x, y) {error} px", flush=True)
            if np.max(abs(error)) >= BOARD_PITCH / 2 and np.max(
                    abs(error - LIFT_PITCH * np.rint(error / LIFT_PITCH))) <= 8:
                # A neighboring cell can match the lifted shape almost exactly.
                trace["suspect_alignment"] = error.tolist()
                trace["alignment_skipped"] = "Possible whole-cell false match"
                aligned = True
                break
            if np.max(abs(error)) <= RELEASE_TOLERANCE:
                aligned = True
                break
            if attempt < 2:
                # Estimate axis response only where the finger travelled far enough.
                travelled = position - origin
                gain = initial_gain.copy()
                np.divide(desired_motion + error, travelled, out=gain, where=abs(travelled) >= 100)
                correction = error / np.clip(gain, .8, 1.3)
                trace["stage"] = "correction"
                await travel(position - correction, 7)
        if not aligned:
            raise PlacementFailed("Could not align the piece")
    except BaseException as error:
        # Keep the original error even if the transport also fails during cleanup.
        try:
            if not isinstance(error, USB_ERRORS) and trace["segments"]:
                await travel(origin, 18)
                trace["return_attempted"] = True
        except Exception as cleanup:
            trace["return_error"] = type(cleanup).__name__
        try:
            await send(DIGITIZER_EVENT_END)
            trace["release"] = "cleanup"
        except Exception as cleanup:
            trace["release_error"] = type(cleanup).__name__
        raise
    trace["stage"] = "release"
    await send(DIGITIZER_EVENT_END)
    trace["release"] = "unconfirmed" if "alignment_skipped" in trace else "aligned"


class Grid(tk.Canvas):
    def __init__(self, parent, size, step):
        super().__init__(parent, width=size*step, height=size*step, highlightthickness=0)
        self.step = step
        self.values = np.zeros((size, size), dtype=int)
        self.editable = False
        self.bind("<Button-1>", self.toggle)
        self.draw()

    def toggle(self, event):
        if self.editable:
            r, c = event.y // self.step, event.x // self.step
            if 0 <= r < len(self.values) and 0 <= c < len(self.values):
                self.values[r, c] = int(self.values[r, c] != 1)
                self.draw()

    def draw(self):
        self.delete("all")
        for (r, c), v in np.ndenumerate(self.values):
            x, y = c*self.step, r*self.step
            color = {-1: "#e39247", 0: "#233443", 1: "#59d5bc"}[v]
            self.create_rectangle(x, y, x+self.step, y+self.step, fill=color, outline="#101b26")
