#!/usr/bin/env python3
"""
Silence Adjuster

Finds the pauses in a spoken-word audio file (e.g. TTS meditation tracks) and
replaces each one with a pause of random length between a lower and upper limit.

Usage:
    python silence-adjuster.py INPUT OUTPUT LOWER_LIMIT UPPER_LIMIT [options]

Run with --help for all options.
"""

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile

from pydub import AudioSegment
from pydub.silence import detect_silence

DEFAULT_RELATIVE_THRESHOLD = 16  # dB below the file's average loudness
DEFAULT_BITRATE = "192k"


def probe(path):
    """Return ffprobe's format info (bit_rate, tags, ...) for a file, or {}."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path],
            capture_output=True, text=True, check=True,
        ).stdout
        return json.loads(out).get("format", {})
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
        return {}


def pick_bitrate(input_file, requested):
    """Use the requested bitrate, else the source's, else a sensible default."""
    if requested:
        return requested
    bit_rate = probe(input_file).get("bit_rate")
    if bit_rate and bit_rate.isdigit():
        kbps = max(int(bit_rate) // 1000, 64)
        return f"{kbps}k"
    return DEFAULT_BITRATE


def copy_metadata(source, encoded, destination):
    """
    Copy tags and cover art from source onto the freshly encoded file.
    Falls back to the encoded file unchanged if ffmpeg can't do it.
    """
    with tempfile.TemporaryDirectory() as tmp:
        merged = os.path.join(tmp, "merged" + os.path.splitext(destination)[1])
        cmd = [
            "ffmpeg", "-v", "error", "-y",
            "-i", encoded, "-i", source,
            "-map", "0:a", "-map", "1:v?",
            "-map_metadata", "1",
            "-c", "copy",
        ]
        if destination.lower().endswith(".mp3"):
            cmd += ["-id3v2_version", "3"]
        cmd.append(merged)
        if subprocess.run(cmd, capture_output=True).returncode == 0:
            shutil.move(merged, destination)
            return True
    shutil.move(encoded, destination)
    return False


def matching_silence(audio, duration_ms):
    """Digital silence in the same format as `audio`, so segments join cleanly."""
    return (
        AudioSegment.silent(duration=duration_ms, frame_rate=audio.frame_rate)
        .set_channels(audio.channels)
        .set_sample_width(audio.sample_width)
    )


def adjust_silences(
    input_file,
    output_file,
    min_silence,
    max_silence,
    threshold=None,
    min_pause_ms=500,
    padding_ms=100,
    fade_ms=30,
    bitrate=None,
    seed=None,
    verbose=False,
):
    """
    Replace every pause between speech in input_file with a pause of random
    length between min_silence and max_silence seconds, and write output_file.

    Silence before the first sound and after the last sound is left as it is.
    The `padding_ms` of original audio on either side of each pause is kept
    (and faded), so quiet word endings and breaths are not clipped. The
    padding counts towards the new pause length.
    """
    rng = random.Random(seed)
    min_ms = min_silence * 1000
    max_ms = max_silence * 1000

    print(f"Loading audio file: {input_file}")
    audio = AudioSegment.from_file(input_file)

    if audio.dBFS == -math.inf:
        print("Error: the input file is completely silent")
        sys.exit(1)

    if threshold is None:
        threshold = audio.dBFS - DEFAULT_RELATIVE_THRESHOLD
        print(f"Silence threshold: {threshold:.1f} dBFS "
              f"(average loudness {audio.dBFS:.1f} dBFS minus {DEFAULT_RELATIVE_THRESHOLD} dB)")
    else:
        print(f"Silence threshold: {threshold:.1f} dBFS")

    print("Detecting silences...")
    silences = detect_silence(
        audio,
        min_silence_len=min_pause_ms,
        silence_thresh=threshold,
        seek_step=10,
    )

    # Leave lead-in and tail silence alone: only adjust pauses between sounds.
    interior = [(s, e) for s, e in silences if s > 0 and e < len(audio)]
    print(f"Found {len(interior)} pauses to adjust"
          + (" (lead-in/tail silence left unchanged)" if len(silences) > len(interior) else ""))

    pieces = []
    last_end = 0
    for i, (start, end) in enumerate(interior, 1):
        pieces.append(audio[last_end:start])

        new_ms = rng.uniform(min_ms, max_ms)
        # Keep some original audio on each side, but never more than half of
        # either the original pause or the new one.
        pad = int(min(padding_ms, (end - start) / 2, new_ms / 2))
        fade = min(fade_ms, pad)

        if pad > 0:
            left = audio[start:start + pad]
            right = audio[end - pad:end]
            if fade > 0:
                left = left.fade_out(fade)
                right = right.fade_in(fade)
            pieces.append(left)
        pieces.append(matching_silence(audio, new_ms - 2 * pad))
        if pad > 0:
            pieces.append(right)

        if verbose:
            print(f"  Pause {i}: {(end - start) / 1000:.2f}s -> {new_ms / 1000:.2f}s")
        last_end = end

    pieces.append(audio[last_end:])

    # Join raw bytes once, instead of repeatedly copying a growing segment.
    result = AudioSegment(
        data=b"".join(p.raw_data for p in pieces),
        sample_width=audio.sample_width,
        frame_rate=audio.frame_rate,
        channels=audio.channels,
    )

    print(f"Length: {len(audio) / 1000:.1f}s -> {len(result) / 1000:.1f}s")

    out_format = os.path.splitext(output_file)[1].lstrip(".").lower() or "mp3"
    with tempfile.TemporaryDirectory() as tmp:
        encoded = os.path.join(tmp, "encoded." + out_format)
        export_args = {"format": out_format}
        if out_format in ("mp3", "m4a", "aac", "ogg", "opus"):
            export_args["bitrate"] = pick_bitrate(input_file, bitrate)
        if out_format == "m4a":
            export_args.update(format="ipod", codec="aac")
        print(f"Exporting to: {output_file}"
              + (f" ({export_args['bitrate']})" if "bitrate" in export_args else ""))
        result.export(encoded, **export_args)
        copy_metadata(input_file, encoded, output_file)

    print("Done!")
    return result


def seconds(value):
    """argparse type: a finite, non-negative number of seconds."""
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{value}' is not a number")
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError(f"'{value}' must be a finite number of seconds, 0 or more")
    return number


def main():
    parser = argparse.ArgumentParser(
        description="Replace the pauses in a spoken-word audio file with "
                    "random-length pauses between LOWER_LIMIT and UPPER_LIMIT seconds.",
    )
    parser.add_argument("input", help="input audio file (mp3, wav, m4a, ...)")
    parser.add_argument("output", help="output audio file; format comes from its extension")
    parser.add_argument("lower_limit", type=seconds, help="shortest new pause, in seconds")
    parser.add_argument("upper_limit", type=seconds, help="longest new pause, in seconds")
    parser.add_argument("--threshold", type=float, metavar="DBFS",
                        help="anything quieter than this counts as silence, e.g. -45 "
                             f"(default: {DEFAULT_RELATIVE_THRESHOLD} dB below the file's average loudness)")
    parser.add_argument("--min-pause", type=int, default=500, metavar="MS",
                        help="only gaps at least this long are treated as pauses (default: 500)")
    parser.add_argument("--padding", type=int, default=100, metavar="MS",
                        help="original audio kept on each side of a pause (default: 100)")
    parser.add_argument("--fade", type=int, default=30, metavar="MS",
                        help="fade applied where kept audio meets new silence (default: 30)")
    parser.add_argument("--bitrate", metavar="RATE",
                        help="output bitrate, e.g. 192k (default: same as input)")
    parser.add_argument("--seed", type=int,
                        help="random seed, for repeatable results")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="print every pause's old and new length")
    args = parser.parse_args()

    if not os.path.isfile(args.input):
        parser.error(f"input file '{args.input}' does not exist")
    if args.lower_limit > args.upper_limit:
        parser.error("lower limit cannot be greater than upper limit")
    if args.min_pause <= 0 or args.padding < 0 or args.fade < 0:
        parser.error("--min-pause must be positive; --padding and --fade cannot be negative")
    if os.path.abspath(args.input) == os.path.abspath(args.output):
        parser.error("output must be a different file from the input")

    if args.upper_limit * 1000 < args.min_pause:
        print(f"Warning: pauses shorter than {args.min_pause} ms are not detected, so any "
              f"between {args.upper_limit}s and {args.min_pause} ms will be left unchanged. "
              f"Use --min-pause {int(args.upper_limit * 1000)} or lower to include them.")

    adjust_silences(
        args.input,
        args.output,
        args.lower_limit,
        args.upper_limit,
        threshold=args.threshold,
        min_pause_ms=args.min_pause,
        padding_ms=args.padding,
        fade_ms=args.fade,
        bitrate=args.bitrate,
        seed=args.seed,
        verbose=args.verbose,
    )


if __name__ == "__main__":
    main()
