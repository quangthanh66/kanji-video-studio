"""
gpu_tts.py — Strict Local-GPU Text-to-Speech via Piper VITS ONNX
Runs ONLY on a dedicated GPU provider (CUDAExecutionProvider or DmlExecutionProvider).
Never falls back to CPU or cloud TTS.
"""
from __future__ import annotations

import json
import os
import re
import wave
from pathlib import Path
from typing import Dict, List, Tuple

import espeakng_loader
import numpy as np
import onnxruntime as ort
from phonemizer.backend import EspeakBackend
from phonemizer.backend.espeak.wrapper import EspeakWrapper

SR_OUT = 44100
MODEL_DIR = Path(__file__).resolve().parent / "assets" / "tts"

# Voice registry: maps logical names (and legacy names) to local Piper ONNX models
VOICE_FILES = {
    "ryan": "en_US-ryan-high.onnx",
    "amy": "en_US-amy-medium.onnx",
    "en-US-AvaMultilingualNeural": "en_US-amy-medium.onnx",
    "en-US-AndrewMultilingualNeural": "en_US-ryan-high.onnx",
}

_SESSIONS: Dict[str, Tuple[ort.InferenceSession, dict, str]] = {}
_ESPEAK_READY = False
_BACKENDS: Dict[str, EspeakBackend] = {}


def _init_espeak() -> None:
    global _ESPEAK_READY
    if _ESPEAK_READY:
        return
    lib_path = espeakng_loader.get_library_path()
    data_path = espeakng_loader.get_data_path()
    EspeakWrapper.set_library(lib_path)
    EspeakWrapper.set_data_path(data_path)
    os.environ["ESPEAK_DATA_PATH"] = str(data_path)
    _ESPEAK_READY = True


def _get_espeak_backend(lang: str) -> EspeakBackend:
    _init_espeak()
    if lang not in _BACKENDS:
        _BACKENDS[lang] = EspeakBackend(
            language=lang,
            preserve_punctuation=True,
            with_stress=True,
        )
    return _BACKENDS[lang]


def _pick_gpu_provider() -> str:
    avail = ort.get_available_providers()
    for p in ("CUDAExecutionProvider", "DmlExecutionProvider"):
        if p in avail:
            return p
    raise RuntimeError(
        f"GPU TTS required, but no GPU ONNX provider is available! Found: {avail}. "
        "Install onnxruntime-directml (AMD/Intel) or onnxruntime-gpu (NVIDIA)."
    )


def _load_voice(voice: str) -> Tuple[ort.InferenceSession, dict, str]:
    fname = VOICE_FILES.get(voice, voice if voice.endswith(".onnx") else "en_US-ryan-high.onnx")
    model_path = MODEL_DIR / fname
    cfg_path = Path(str(model_path) + ".json")
    if not model_path.exists() or not cfg_path.exists():
        # Fallback to amy if ryan not downloaded
        alt = MODEL_DIR / "en_US-amy-medium.onnx"
        if alt.exists() and Path(str(alt) + ".json").exists():
            model_path, cfg_path = alt, Path(str(alt) + ".json")
        else:
            raise FileNotFoundError(f"Piper GPU TTS model missing: {model_path}")

    key = str(model_path)
    if key in _SESSIONS:
        return _SESSIONS[key]

    gpu_provider = _pick_gpu_provider()
    sess_opts = ort.SessionOptions()
    if gpu_provider == "DmlExecutionProvider":
        sess_opts.enable_mem_pattern = False
        sess_opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL

    sess = ort.InferenceSession(str(model_path), sess_options=sess_opts, providers=[gpu_provider])
    if gpu_provider not in sess.get_providers():
        raise RuntimeError(f"Failed to bind Piper TTS session to {gpu_provider}. Active: {sess.get_providers()}")

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    _SESSIONS[key] = (sess, cfg, gpu_provider)
    print(f"    [GPU TTS] Loaded {model_path.name} strictly on {gpu_provider}")
    return sess, cfg, gpu_provider


def _parse_rate(rate: str | float | None) -> float:
    if rate is None:
        return 1.0
    if isinstance(rate, (int, float)):
        return max(0.6, min(1.8, float(rate)))
    m = re.match(r"^\s*([+-]?\d+(?:\.\d+)?)\s*%\s*$", str(rate))
    if m:
        return max(0.6, min(1.8, 1.0 + float(m.group(1)) / 100.0))
    return 1.0


def _text_to_ids(text: str, cfg: dict) -> List[int]:
    lang = cfg.get("espeak", {}).get("voice", "en-us")
    backend = _get_espeak_backend(lang)
    phonemes = backend.phonemize([text], strip=True)[0]
    id_map = cfg["phoneme_id_map"]
    ids: List[int] = []
    bos = id_map.get("^", [1])
    eos = id_map.get("$", [2])
    pad = id_map.get("_", [0])
    ids.extend(bos)
    for ch in phonemes:
        if ch in id_map:
            ids.extend(id_map[ch])
            ids.extend(pad)
    ids.extend(eos)
    return ids


def _resample(sig: np.ndarray, src_sr: int, dst_sr: int) -> np.ndarray:
    if src_sr == dst_sr or len(sig) == 0:
        return sig.astype(np.float32)
    n_out = int(round(len(sig) * dst_sr / src_sr))
    x_old = np.linspace(0.0, 1.0, len(sig), endpoint=False)
    x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.interp(x_new, x_old, sig).astype(np.float32)


def _save_wav_44k(path: Path, sig: np.ndarray, src_sr: int) -> float:
    sig44 = _resample(sig, src_sr, SR_OUT)
    loud = np.nonzero(np.abs(sig44) > 0.015)[0]
    if len(loud):
        pad = int(0.03 * SR_OUT)
        i0 = max(0, int(loud[0]) - pad)
        i1 = min(len(sig44), int(loud[-1]) + pad)
        sig44 = sig44[i0:i1]
    peak = float(np.max(np.abs(sig44))) if len(sig44) else 0.0
    if peak > 0.01:
        sig44 = sig44 * (0.88 / peak)
    sig44 = np.clip(sig44, -0.99, 0.99)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR_OUT)
        wf.writeframes((sig44 * 32767.0).astype(np.int16).tobytes())
    return len(sig44) / SR_OUT


def _estimate_word_timings(text: str, total_dur: float) -> List[Tuple[float, float, str]]:
    tokens = [w for w in re.split(r"\s+", text.strip()) if w]
    if not tokens:
        return []
    weights = []
    for tok in tokens:
        clean = re.sub(r"[^A-Za-z0-9\u3040-\u30ff\u4e00-\u9fff]", "", tok)
        w = max(1.5, float(len(clean)))
        if tok.endswith((",", ";", "—", "-")):
            w += 2.2
        elif tok.endswith((".", "!", "?", ":")):
            w += 3.0
        weights.append(w)
    s = sum(weights) or 1.0
    out: List[Tuple[float, float, str]] = []
    cur = 0.02
    usable = max(0.1, total_dur - 0.04)
    for tok, w in zip(tokens, weights):
        d = usable * (w / s)
        out.append((cur, d, tok))
        cur += d
    return out


def synth_gpu_voice(text: str, voice: str, rate: str | float, out_wav: Path) -> float:
    vv = _vv_style(voice)
    if vv is not None:
        return synth_voicevox(text, vv, rate, out_wav)
    sess, cfg, _ = _load_voice(voice)
    ids = _text_to_ids(text, cfg)
    x = np.array([ids], dtype=np.int64)
    xl = np.array([len(ids)], dtype=np.int64)

    inf = cfg.get("inference", {})
    noise_scale = float(inf.get("noise_scale", 0.667))
    base_len_scale = float(inf.get("length_scale", 1.0))
    noise_w = float(inf.get("noise_w", 0.8))
    speed = _parse_rate(rate)
    length_scale = base_len_scale / speed

    scales = np.array([noise_scale, length_scale, noise_w], dtype=np.float32)
    feeds = {"input": x, "input_lengths": xl, "scales": scales}
    if any(inp.name == "sid" for inp in sess.get_inputs()):
        feeds["sid"] = np.array([0], dtype=np.int64)

    out = sess.run(None, feeds)[0]
    audio = np.squeeze(out).astype(np.float32)
    src_sr = int(cfg.get("audio", {}).get("sample_rate", 22050))
    return _save_wav_44k(out_wav, audio, src_sr)


def synth_gpu_voice_words(
    text: str, voice: str, rate: str | float, out_wav: Path
) -> Tuple[float, List[Tuple[float, float, str]]]:
    dur = synth_gpu_voice(text, voice, rate, out_wav)
    words = _estimate_word_timings(text, dur)
    return dur, words


# ----------------------------------------------------------------------------------------------
# Japanese voices: VOICEVOX core on DirectML / CUDA (assets/voicevox, fetched by setup.ps1).
# Credit is required when posting: "VOICEVOX:冥鳴ひまり" / "VOICEVOX:玄野武宏" (see VOICEVOX_CREDITS).
# ----------------------------------------------------------------------------------------------
VV_DIR = Path(__file__).resolve().parent / "assets" / "voicevox"
VV_VOICES = {                     # logical name -> (style_id, credit name)
    "ja-JP-NanamiNeural": (14, "冥鳴ひまり"),   # calm adult female (staff, announcer)
    "ja-JP-KeitaNeural": (11, "玄野武宏"),      # natural young male
    "ja_female": (14, "冥鳴ひまり"),
    "ja_male": (11, "玄野武宏"),
    "ja_male_deep": (13, "青山龍星"),
}
VOICEVOX_CREDITS: set = set()
_VV = {"syn": None, "loaded": set(), "style_file": None}


def _vv_style(voice: str):
    if voice in VV_VOICES:
        return VV_VOICES[voice][0]
    m = re.match(r"^vv:(\d+)$", str(voice))
    return int(m.group(1)) if m else None


def _vv_synth():
    if _VV["syn"] is not None:
        return _VV["syn"]
    from voicevox_core.blocking import Onnxruntime, OpenJtalk, Synthesizer, VoiceModelFile
    if not VV_DIR.exists():
        raise RuntimeError("VOICEVOX not installed: run setup.ps1 (downloads assets/voicevox).")
    os.add_dll_directory(str(VV_DIR / "additional_libraries"))
    # Preload the bundled DirectML.dll by full path: otherwise Windows may hand voicevox the old
    # System32 copy, which fails with 887A0004 (feature level not supported).
    import ctypes
    ctypes.WinDLL(str(VV_DIR / "additional_libraries" / "DirectML.dll"))
    ort_rt = Onnxruntime.load_once(filename=str(VV_DIR / "onnxruntime" / "lib" / "voicevox_onnxruntime.dll"))
    dev = ort_rt.supported_devices()
    if not (dev.dml or dev.cuda):
        raise RuntimeError(f"VOICEVOX needs a GPU (DirectML/CUDA). Supported: {dev}")
    ojt = OpenJtalk(str(VV_DIR / "dict" / "open_jtalk_dic_utf_8-1.11"))
    syn = Synthesizer(ort_rt, ojt, acceleration_mode="GPU")
    if not syn.is_gpu_mode:
        raise RuntimeError("VOICEVOX synthesizer did not start in GPU mode.")
    files = {}
    for vvm in sorted((VV_DIR / "models" / "vvms").glob("*.vvm")):
        if vvm.name[0] in "ns":          # skip the generic n*/s* packs, character packs only
            continue
        with VoiceModelFile.open(str(vvm)) as m:
            for c in m.metas:
                for st in c.styles:
                    files.setdefault(st.id, vvm)
    _VV.update(syn=syn, style_file=files, VoiceModelFile=VoiceModelFile)
    print("    [GPU TTS] VOICEVOX ready on GPU (DirectML/CUDA)")
    return syn


def synth_voicevox(text: str, style_id: int, rate, out_wav: Path) -> float:
    syn = _vv_synth()
    vvm = _VV["style_file"].get(style_id)
    if vvm is None:
        raise RuntimeError(f"VOICEVOX style {style_id} not found")
    if vvm not in _VV["loaded"]:
        with _VV["VoiceModelFile"].open(str(vvm)) as m:
            syn.load_voice_model(m)
        _VV["loaded"].add(vvm)
    q = syn.create_audio_query(text, style_id)
    q.speed_scale = _parse_rate(rate)
    q.pre_phoneme_length = 0.05
    q.post_phoneme_length = 0.08
    wav_bytes = syn.synthesis(q, style_id)
    import io
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        sr = wf.getframerate()
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32767.0
    for name, (sid, credit) in VV_VOICES.items():
        if sid == style_id:
            VOICEVOX_CREDITS.add(credit)
    return _save_wav_44k(out_wav, pcm, sr)
