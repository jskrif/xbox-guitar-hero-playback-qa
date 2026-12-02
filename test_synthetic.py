"""Exercise the analyzer with generated pictures and sound in an isolated temporary directory."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    # Put temporary generated media beside the source when no test temp folder is supplied.
    root = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="synthetic-",dir=os.environ.get("QA_TEST_TMP", root)) as tmp:
        folder = Path(tmp)
        clip, labels, output = folder/"signal.mkv", folder/"segments.json", folder/"report"
        # Hold frames 26-36 of a moving scene. Draw a single-frame flash at 1.833s.
        # Mute the synthetic tone only between 2.1s and 2.5s.
        subprocess.run([
            "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
            "testsrc2=size=320x180:rate=30:duration=3", "-f", "lavfi", "-i",
            "sine=frequency=440:sample_rate=48000:duration=3", "-filter_complex",
            "[0:v]split[a][b];[a][b]freezeframes=first=27:last=36:replace=26,"
            "drawbox=x=170:y=15:w=55:h=45:color=white:t=fill:enable='eq(n,55)'[v];"
            "[1:a]volume=0:enable='between(t,2.1,2.5)'[s]", "-map", "[v]", "-map", "[s]",
            "-c:v", "ffv1", "-c:a", "pcm_s16le", str(clip)
        ],check=True)
        labels.write_text(json.dumps([dict(start_s=0,end_s=1.5,kind="scored_gameplay"),
                                      dict(start_s=1.6,end_s=2.0,kind="menu")]))
        subprocess.run([sys.executable, str(root/"analyze_capture.py"), str(clip),
                        "--output",str(output),"--segments",str(labels)],check=True)
        report = json.loads((output/"summary.json").read_text())
        rows = [json.loads(line) for line in (output/"events.jsonl").read_text().splitlines()]
        hold = next(r for r in rows if r["event"]=="hold_after_motion" and r["start_s"]<=.9<r["end_s"])
        flash = next(r for r in rows if r["event"]=="single_frame_return" and abs(r["start_s"]-55/30)<.04)
        quiet = next(r for r in rows if r["event"]=="audio_silence" and r["start_s"]<2.28<r["end_s"])
        assert .29<=hold["duration_s"]<=.42 and hold["context"]=="scored_gameplay", hold
        assert flash["context"]=="menu" and flash["pixels"]>=100,flash
        assert abs(quiet["start_s"]-2.1)<.05 and abs(quiet["end_s"]-2.5)<.05 and quiet["context"]=="unknown",quiet
        assert report["video"]["frames"]==90 and report["audio_present"]
        assert all(r["event"]!="video_timestamp_gap" for r in rows)
        # A VFR clip with timestamps preserved should expose the deliberate encoder gap.
        second = folder/"gap.mkv"
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","lavfi","-i",
                        "testsrc2=size=160x90:rate=30:duration=1",
                        "-vf","select='not(between(n,12,16))'","-fps_mode","vfr","-c:v","ffv1",str(second)],check=True)
        subprocess.run([sys.executable,str(root/"analyze_capture.py"),str(second),
                        "--output",str(folder/"second")],check=True)
        report2=json.loads((folder/"second"/"summary.json").read_text())
        assert not report2["audio_present"]
        gaps=[json.loads(r) for r in (folder/"second"/"events.jsonl").read_text().splitlines()]
        assert any(r["event"]=="video_timestamp_gap" and .18<r["duration_s"]<.22 for r in gaps)
        print(json.dumps(dict(hold=hold,flash=flash,silence=quiet,frames=90,timestamp_gap="detected"),indent=2))


if __name__ == "__main__":
    main()
