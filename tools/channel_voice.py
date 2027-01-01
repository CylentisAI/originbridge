"""Optional process-isolated speech recognition. No downloads, logging or file storage."""
import io
import json
import sys
from importlib.util import find_spec
from pathlib import Path


def installed():
    """Check dependencies and local cache without loading a model or using the network."""
    if not all(find_spec(module) for module in (
            "av", "faster_whisper", "onnxruntime", "numpy", "ctranslate2", "huggingface_hub", "tokenizers")):
        return False
    from huggingface_hub import try_to_load_from_cache
    for name in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt"):
        source = try_to_load_from_cache("Systran/faster-whisper-base", name)
        if not isinstance(source, str) or not Path(source).is_file():
            return False
    return True


def samples(data):
    import av
    import numpy as np

    if not 1 <= len(data) <= 4 * 1024 * 1024:
        raise ValueError
    with av.open(io.BytesIO(data), mode="r", options={"protocol_whitelist": "pipe"}) as source:
        if source.streams.video or len(source.streams.audio) != 1:
            raise ValueError
        # No playlists, external references or arbitrary demuxers.
        formats = set(source.format.name.split(","))
        if not formats & {"ogg", "mp3", "wav", "webm", "mov", "mp4", "m4a", "matroska", "aac", "amr"}:
            raise ValueError
        codec = source.streams.audio[0].codec_context
        if "ogg" in formats and (codec.name not in {"opus", "libopus"} or codec.channels != 1):
            raise ValueError
        converter = av.AudioResampler(format="s16", layout="mono", rate=16000)
        buf = bytearray()
        for n, frame in enumerate(source.decode(audio=0)):
            if n > 8000:
                raise ValueError
            for part in converter.resample(frame):
                buf.extend(part.to_ndarray().tobytes())
                if len(buf) > 32000 * 45:
                    raise ValueError
        for part in converter.resample(None):
            buf.extend(part.to_ndarray().tobytes())
    if not 8000 <= len(buf) <= 32000 * 45:
        raise ValueError
    return np.frombuffer(buf, dtype=np.int16).astype(np.float32) / 32768


def transcript(segments):
    """Never join around a doubtful clause or cut off a final condition."""
    parts = []
    for seg in segments:
        if not seg.text.strip():
            continue
        if not (seg.no_speech_prob < 0.6 and seg.avg_logprob > -1):
            return ""
        parts.append(seg.text.strip())
    text = " ".join(parts)
    return text if len(text) <= 1000 else ""


def main():
    if sys.argv[1:] == ["--check"]:
        print("ready" if installed() else "unavailable")
        return
    audio = samples(sys.stdin.buffer.read(4 * 1024 * 1024 + 1))
    from faster_whisper import WhisperModel
    model = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2, local_files_only=True)
    segments, _ = model.transcribe(audio, beam_size=3, vad_filter=True, condition_on_previous_text=False)
    print(json.dumps({"transcript": transcript(segments)}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("{}")
