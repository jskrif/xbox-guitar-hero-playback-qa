"""Triage captured video and audio using FFmpeg and a bounded window of decoded frames."""
import argparse
from contextlib import contextmanager
from collections import Counter, deque
from fractions import Fraction
import fcntl
import json
import math
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import tempfile

import numpy as np


WIDTH, HEIGHT = 192, 108
HOLD_SECONDS = 0.10
FLASH_DIFFERENCE = 45
MIN_FLASH_PIXELS = 12
SILENCE_DB = -50
SILENCE_SECONDS = 0.20
SHOWINFO = re.compile(r"showinfo[^\n]*?\bn:\s*\d+\s+pts:\s*[-\d]+\s+pts_time:\s*([-+\deE.]+)")


def scan_media(path):
    fields = "format=duration:stream=index,codec_type,codec_name,width,height,start_time,avg_frame_rate,r_frame_rate,sample_rate,channels"
    raw = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", fields,
                                   "-of", "json", str(path)], timeout=90)
    return json.loads(raw)


def read_segments(path):
    if not path:
        return []
    rows = json.loads(path.read_text())
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array of timeline intervals")
    result = []
    for row in rows:
        start, end = float(row["start_s"]), float(row["end_s"])
        if not 0 <= start < end or not math.isfinite(end):
            raise ValueError("Timeline intervals must have finite, increasing endpoints")
        if row["kind"] not in ("menu", "scored_gameplay", "unknown"):
            raise ValueError("Unrecognized interval kind")
        result.append(dict(start_s=start, end_s=end, kind=row["kind"]))
    result.sort(key=lambda region: region["start_s"])
    if any(a["end_s"] > b["start_s"] for a, b in zip(result, result[1:])):
        raise ValueError("Timeline intervals overlap")
    return result


class Events:
    def __init__(self, stream, segments):
        self.stream = stream
        self.segments = segments
        self.totals = Counter()
        self.by_context = Counter()

    def add(self, kind, start, end, **values):
        context = "unknown"
        for row in self.segments:
            if start >= row["start_s"] and end <= row["end_s"]:
                context = row["kind"]
                break
            if start < row["end_s"] and end > row["start_s"]:
                context = "mixed"
        record = dict(event=kind, start_s=round(start, 5), end_s=round(end, 5),
                      duration_s=round(end-start, 5), context=context, **values)
        self.stream.write(json.dumps(record, allow_nan=False) + "\n")
        self.totals[kind] += 1
        self.by_context[context] += 1


def decoded_video(path):
    # showinfo reports the PTS of precisely the frames sent to this output.
    # Constant frame-rate resampling here would fabricate or remove holds.
    vf = (f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
          f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,format=gray,"
          "setpts=PTS-STARTPTS,showinfo=checksum=0")
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "info", "-nostats",
           "-filter_threads", "1", "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn",
           "-vf", vf, "-fps_mode", "passthrough", "-threads:v", "1", "-pix_fmt", "gray",
           "-f", "rawvideo", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    times = queue.Queue(maxsize=64)
    stopped = threading.Event()
    errors = deque(maxlen=8)

    def put(value):
        while not stopped.is_set():
            try:
                times.put(value, timeout=.2)
                return
            except queue.Full:
                pass

    def read_times():
        try:
            for raw in proc.stderr:
                line = raw.decode(errors="replace")
                found = SHOWINFO.search(line)
                if found:
                    put(float(found.group(1)))
                elif "error" in line.lower() or "invalid" in line.lower():
                    errors.append(line.strip()[:300])
        finally:
            put(None)

    reader = threading.Thread(target=read_times, daemon=True)
    reader.start()
    try:
        size = WIDTH * HEIGHT
        while block := proc.stdout.read(size):
            if len(block) != size:
                raise RuntimeError("FFmpeg returned an incomplete frame")
            ts = times.get(timeout=60)
            if ts is None:
                raise RuntimeError("FFmpeg frame timestamp missing")
            yield ts, np.frombuffer(block, np.uint8).reshape(HEIGHT, WIDTH).astype(np.int16)
        if proc.wait(timeout=60) or times.get(timeout=60) is not None:
            raise RuntimeError("Video decode failed or frame/timestamp counts differ. " + " ".join(errors))
    finally:
        stopped.set()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        reader.join(timeout=5)
        proc.stdout.close()
        proc.stderr.close()


def scan_video(path, profile, events):
    try:
        rate = float(Fraction(profile.get("avg_frame_rate", "0/1")))
    except (ZeroDivisionError, ValueError):
        rate = 0
    nominal = 1 / rate if rate > 0 else None
    previous = middle = None
    previous_time = middle_time = hold_start = last_motion = None
    eligible = False
    frozen_count = 0
    intervals = deque(maxlen=31)
    count = 0

    def finish_hold(end):
        if hold_start is not None and end-hold_start+1e-6 >= HOLD_SECONDS and frozen_count >= 3:
            kind = "hold_after_motion" if eligible else "static_interval"
            events.add(kind, hold_start, end, near_duplicate_intervals=frozen_count)

    for ts, current in decoded_video(path):
        count += 1
        if middle is not None:
            dt = ts-middle_time
            if dt <= 0:
                finish_hold(middle_time)
                events.add("video_nonincreasing_timestamp", min(ts, middle_time), max(ts, middle_time),
                           previous_pts_s=round(middle_time, 5), current_pts_s=round(ts, 5))
                previous, middle, previous_time, middle_time = None, current, None, ts
                frozen_count, hold_start, last_motion = 0, None, None
                continue
            baseline = float(np.median(intervals)) if len(intervals) >= 5 else nominal
            if baseline and dt > max(1.8*baseline, baseline+.012):
                events.add("video_timestamp_gap", middle_time, ts, reference_interval_s=round(baseline, 6))
            if baseline is None or dt < 1.8*baseline:
                intervals.append(dt)
            delta = np.abs(current-middle)
            near = float(delta.mean()) <= .45 and float((delta > 5).mean()) <= .007
            if near:
                if hold_start is None:
                    hold_start = middle_time
                    eligible = last_motion is not None and middle_time-last_motion < .5
                frozen_count += 1
            else:
                finish_hold(ts)
                hold_start = None
                frozen_count = 0
                if delta.mean() >= .8 or (delta > 8).mean() >= .012:
                    last_motion = ts
            adjacent = baseline is None or max(dt, middle_time-previous_time if previous_time is not None else 0) <= 1.8*baseline
            if previous is not None and adjacent:
                # Detect compact patches that brighten/darken and return to the prior appearance.
                different = ((np.abs(middle-previous) >= FLASH_DIFFERENCE) &
                             (delta >= FLASH_DIFFERENCE) & (np.abs(current-previous) <= 16))
                tiles = different.reshape(HEIGHT//6, 6, WIDTH//6, 6).sum(axis=(1,3))
                support = np.repeat(np.repeat(tiles >= 4, 6, axis=0), 6, axis=1)
                yy, xx = np.nonzero(different & support)
                if len(xx) >= MIN_FLASH_PIXELS:
                    events.add("single_frame_return", middle_time, ts, pixels=len(xx),
                               fraction=round(len(xx)/(WIDTH*HEIGHT), 5),
                               bounds_xyxy_normalized=[round(xx.min()/WIDTH, 4), round(yy.min()/HEIGHT, 4),
                                                        round((xx.max()+1)/WIDTH, 4), round((yy.max()+1)/HEIGHT, 4)])
        previous, middle = middle, current
        previous_time, middle_time = middle_time, ts
    if not count:
        raise ValueError("The video has no decodable frames")
    step = float(np.median(intervals)) if intervals else (nominal or 0)
    end_s = middle_time + step
    finish_hold(end_s)
    return dict(frames=count, last_frame_s=middle_time, estimated_end_s=round(end_s, 5),
                recent_median_interval_s=round(step, 6))


def scan_audio(path, offset, events):
    # asetpts aligns silence times to the first audio packet; offset maps them onto the video clock.
    filt = f"asetpts=PTS-STARTPTS,silencedetect=noise={SILENCE_DB}dB:d={SILENCE_SECONDS}"
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-loglevel", "info", "-i", str(path),
           "-map", "0:a:0", "-vn", "-sn", "-dn", "-af", filt, "-f", "null", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
    start = None
    try:
        for line in proc.stderr:
            begin = re.search(r"silence_start:\s*([-+\deE.]+)", line)
            finish = re.search(r"silence_end:\s*([-+\deE.]+)", line)
            if begin:
                start = float(begin.group(1)) + offset
            if finish and start is not None:
                events.add("audio_silence", start, float(finish.group(1))+offset, threshold_db=SILENCE_DB)
                start = None
        if proc.wait():
            raise RuntimeError("Audio decode failed")
    finally:
        if proc.poll() is None:proc.kill()
        proc.wait()
        proc.stderr.close()


@contextmanager
def output_transaction(output):
    output.mkdir(parents=True, exist_ok=True)
    # flock releases on process exit. A retry can recover an interrupted result.
    with (output/".analyzer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (output/"summary.json").exists():
            raise FileExistsError("Output directory already contains a completed result")
        with tempfile.TemporaryDirectory(prefix=".analysis-", dir=output) as name:
            stage = Path(name)
            yield stage
            (stage/"events.jsonl").replace(output/"events.jsonl")
            (stage/"summary.json").replace(output/"summary.json")


def stream_start(stream):
    value = stream.get("start_time")
    return float(value) if value not in (None, "N/A") else 0.0


def analyze(path, output, labels):
    if not path.is_file():
        raise ValueError("Supply a local capture file")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("FFmpeg and ffprobe must be on PATH")
    info = scan_media(path)
    video = next((s for s in info["streams"] if s["codec_type"]=="video"), None)
    audio = next((s for s in info["streams"] if s["codec_type"]=="audio"), None)
    if not video:
        raise ValueError("The capture has no video stream")
    segments = read_segments(labels)
    with output_transaction(output) as stage:
        analyze_streams(path, info, video, audio, segments, stage)


def analyze_streams(path, info, video, audio, segments, stage):
    temp = stage/"events.jsonl"
    with temp.open("x") as stream:
        events = Events(stream, segments)
        stats = scan_video(path, video, events)
        if audio:
            offset = stream_start(audio) - stream_start(video)
            scan_audio(path, offset, events)
    report = dict(source_file=path.name, metadata=info, timeline="seconds from first video PTS",
                  video=stats, audio_present=bool(audio), segments=segments, counts=dict(events.totals),
                  counts_by_context=dict(events.by_context), events_file="events.jsonl",
                  thresholds=dict(hold_seconds=HOLD_SECONDS, thumbnail_size=[WIDTH,HEIGHT],
                                  minimum_luma_return=FLASH_DIFFERENCE, minimum_supported_pixels=MIN_FLASH_PIXELS,
                                  silence_db=SILENCE_DB, silence_seconds=SILENCE_SECONDS),
                  interpretation=[
                      "The file measures the captured delivery path. Encoder, network and game effects can produce similar candidates.",
                      "Near-identical decoded images after recent motion can indicate a hold. Menus and intentionally still scenes can also qualify.",
                      "Single-frame changes can include normal lighting, notes, UI animation, scene transitions and compression.",
                      "Silence can be authored. Input-to-display latency, controller calibration and the TV image require independent measurements.",
                      "Flicker bounds are normalized to the letterboxed analysis image.",
                      "Timeline labels come only from supplied intervals. Scoring, menu identity and game state are unverified elsewhere.",
                      "Events are streamed in separate video and audio passes. Use timestamps to order them."])
    (stage/"summary.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--segments", type=Path, help="JSON array of confirmed {start_s,end_s,kind} intervals")
    args = parser.parse_args()
    analyze(args.input, args.output, args.segments)
