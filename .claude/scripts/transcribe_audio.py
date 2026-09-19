#!/usr/bin/env python3
"""Transcribe a meeting recording to a timestamped .txt next to the audio file.

Why this exists: Zoom hands over a .txt transcript, but a recording saved from a
phone, a browser or Zoom's local recorder arrives as audio only. Expert Access
sessions produce audio by design, because "recording of guidance" is a
contractual deliverable on the workshop items. Built 17 August 2026 after the
EAC onboarding session arrived as an .m4a and nothing here could read it.

Runs entirely on this Mac. The audio never leaves the machine.

Usage
-----
    python3 .claude/scripts/transcribe_audio.py "path/to/audio.m4a"
    python3 .claude/scripts/transcribe_audio.py "path/to/audio.m4a" --model base
    python3 .claude/scripts/transcribe_audio.py "path/to/audio.m4a" \
        --out "path/to/Session transcript_2026-08-17.txt"

Models: 'small' (default) and 'base' are already cached in ~/.cache/whisper, so
neither needs a download. 'small' is noticeably better on names, product terms
and Zendesk jargon, which is what these recordings are full of, and takes about
one eighth of the audio's length to run. Use 'base' only when speed matters more
than getting "Tymeshift" or "Cotality" right.

Long recordings: run it in the background rather than waiting on it. Roughly
18 minutes of audio took about 2.5 minutes on 'small'.
"""

import argparse
import pathlib
import sys


def format_timestamp(seconds):
    total = int(seconds)
    return "%02d:%02d" % (total // 60, total % 60)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("audio", help="Path to the audio file (m4a, mp3, wav, mp4).")
    ap.add_argument("--model", default="small", choices=["tiny", "base", "small",
                                                         "medium", "large"],
                    help="Whisper model. 'small' and 'base' are cached locally.")
    ap.add_argument("--out", default=None,
                    help="Output .txt path. Defaults to the audio path with a "
                         "'_transcript.txt' suffix, alongside the audio.")
    ap.add_argument("--language", default="en",
                    help="Spoken language, default en. Pass 'auto' to detect.")
    ap.add_argument("--no-timestamps", action="store_true",
                    help="Write plain prose with no [mm:ss] markers.")
    args = ap.parse_args()

    src = pathlib.Path(args.audio).expanduser()
    if not src.is_file():
        sys.exit("not a file: %s" % src)

    out = (pathlib.Path(args.out).expanduser() if args.out
           else src.with_name(src.stem + "_transcript.txt"))

    try:
        import whisper
    except ImportError:
        sys.exit("openai-whisper is not importable. Install with:\n"
                 "    pip3 install -U openai-whisper")

    print("loading model %r" % args.model, flush=True)
    model = whisper.load_model(args.model)

    print("transcribing %s" % src.name, flush=True)
    # fp16=False keeps this on CPU maths. MPS acceleration is available on this
    # Mac but whisper's fp16 path on Apple silicon is unreliable, and a wrong
    # word in a client transcript costs more than the minutes saved.
    result = model.transcribe(
        str(src),
        language=None if args.language == "auto" else args.language,
        fp16=False,
        verbose=False,
    )

    segments = result.get("segments") or []
    if args.no_timestamps:
        body = (result.get("text") or "").strip()
    else:
        body = "\n".join(
            "[%s] %s" % (format_timestamp(s["start"]), s["text"].strip())
            for s in segments
        )

    if not body.strip():
        sys.exit("transcription produced no text — check the audio actually has speech")

    out.write_text(body + "\n", encoding="utf-8")
    print("wrote %s (%d segments)" % (out, len(segments)), flush=True)
    print("\nWhisper is a machine transcript. Speaker names are not labelled and "
          "product terms get mangled, so read it against the audio before quoting "
          "anyone in something a client or colleague will see.", flush=True)


if __name__ == "__main__":
    main()
