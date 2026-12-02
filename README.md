# Silence Adjuster

Reshapes the pauses in spoken-word audio. It is built mainly for text-to-speech (TTS) meditation tracks, where the pauses a TTS engine produces are usually far too short. The script finds each pause between phrases and replaces it with a new pause whose length is picked at random between a lower and an upper limit you choose.

Use it to turn a rushed TTS script into a slow, spacious guided meditation, or to even out pauses in any spoken recording.

## What you need

| Requirement | Why |
|---|---|
| Python 3.8+ | Runs the script |
| [ffmpeg](https://ffmpeg.org/) (includes `ffprobe`) | Decodes and encodes the audio, and copies tags and cover art |
| [pydub](https://github.com/jiaaro/pydub) | Audio loading, silence detection, slicing |
| `audioop-lts` (Python 3.13+ only) | Python 3.13 removed the `audioop` module pydub relies on |

The Python packages are listed in `requirements.txt`, so use a virtual environment.

## Setup

### 1. Install ffmpeg

- **macOS** (Homebrew): `brew install ffmpeg`
- **Ubuntu / Debian**: `sudo apt install ffmpeg`
- **Windows**: `winget install ffmpeg` (or download a build from ffmpeg.org and add its `bin` folder to your PATH)

Check it worked: `ffmpeg -version`

### 2. Create a virtual environment and install the Python packages

macOS / Linux:

```bash
git clone https://github.com/familydude/Silence-Adjuster.git
cd Silence-Adjuster
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
git clone https://github.com/familydude/Silence-Adjuster.git
cd Silence-Adjuster
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run `deactivate` when you're done. Next time, re-activate the `.venv` before running the script.

## Usage

```bash
python silence-adjuster.py INPUT OUTPUT LOWER_LIMIT UPPER_LIMIT [options]
```

| Argument | Meaning |
|---|---|
| `INPUT` | The file to process (MP3, WAV, M4A, or anything else ffmpeg reads) |
| `OUTPUT` | Where to write the result. The format comes from the extension (`.mp3`, `.wav`, `.m4a`, ...). Must differ from `INPUT`; overwritten if it exists |
| `LOWER_LIMIT` | Shortest a new pause may be, in seconds |
| `UPPER_LIMIT` | Longest a new pause may be, in seconds |

### Options

| Option | Default | What it does |
|---|---|---|
| `--threshold DBFS` | 16 dB below the file's average loudness | Anything quieter than this counts as silence, e.g. `--threshold -45` |
| `--min-pause MS` | `500` | Gaps shorter than this are treated as part of the speech and left alone |
| `--padding MS` | `100` | Original audio kept on each side of a pause, so soft word endings and breaths aren't clipped. Counts towards the new pause length |
| `--fade MS` | `30` | Fade applied where the kept audio meets the new silence, to avoid clicks |
| `--bitrate RATE` | Same as the input | Output bitrate for compressed formats, e.g. `192k` |
| `--seed N` | Random | Makes the pause lengths repeatable: the same seed gives the same output |
| `-v`, `--verbose` | Off | Prints each pause's old and new length |

### Examples

Turn a TTS script into a slow meditation with 6–10 seconds between phrases:

```bash
python silence-adjuster.py body-scan-tts.mp3 body-scan.mp3 6 10
```

Same, but repeatable, and showing every pause:

```bash
python silence-adjuster.py body-scan-tts.mp3 body-scan.mp3 6 10 --seed 42 -v
```

Long breathing gaps, but leave the short pauses between clauses alone:

```bash
python silence-adjuster.py breathing.mp3 breathing-slow.mp3 12 15 --min-pause 800
```

Make every pause exactly 3 seconds:

```bash
python silence-adjuster.py talk.mp3 talk-even.mp3 3 3
```

## How it works

1. Loads the audio with pydub (via ffmpeg) and measures its average loudness.
2. Finds every stretch quieter than the threshold that lasts at least `--min-pause`.
3. Silence before the first sound and after the last sound is left as it is. Every pause in between is rebuilt as: a little of the original audio (faded out), new digital silence, a little of the original audio (faded in), adding up to a random length between your limits.
4. Exports in the format of the output file's extension, at the input's bitrate, and copies the input's tags (title, artist, ...) and cover art onto it.

## Troubleshooting

- **Too few pauses found?** The background between phrases may be louder than the threshold, e.g. TTS with added music or a noisy recording. Try `--threshold -35`.
- **Words getting chopped, or pauses found in the middle of words?** Try a lower threshold (e.g. `--threshold -50`) or a larger `--min-pause`.
- **Warning about `--min-pause`?** Your upper limit is shorter than `--min-pause`, so some pauses longer than your limit won't be detected. Lower `--min-pause` as the message suggests.

## Known limitations

- New pauses are pure digital silence. If the source has background music or ambience, it drops out during each pause.
- The whole file is processed in memory. A 30-minute track is fine; multi-hour files need a lot of RAM.
