#!/usr/bin/env python3

import subprocess
import wave
from pathlib import Path

import numpy as np

RATE = 16000
CHANNELS = 8
RECORD_SECONDS = 3.0
TOTAL_FRAMES = int(RATE * RECORD_SECONDS)

BLOCK_FRAMES = 160
BYTES_PER_SAMPLE = 4
BLOCK_BYTES = BLOCK_FRAMES * CHANNELS * BYTES_PER_SAMPLE

DEVICE = "hw:CARD=seeed8micpio,DEV=0"

FRAME_LENGTH = 400
HOP_LENGTH = 160
N_FFT = 512
N_MELS = 24
TIME_BINS = 48


def start_audio():
    command = [
        "arecord",
        "-q",
        "-D", DEVICE,
        "-t", "raw",
        "-f", "S32_LE",
        "-r", str(RATE),
        "-c", str(CHANNELS),
    ]
    return subprocess.Popen(command, stdout=subprocess.PIPE, bufsize=0)


def stop_audio(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def read_block(stream):
    data = bytearray()

    while len(data) < BLOCK_BYTES:
        chunk = stream.read(BLOCK_BYTES - len(data))

        if not chunk:
            raise RuntimeError(
                "Audio recording stopped. Check the ReSpeaker driver "
                "and seeed-codec-heartbeat service."
            )

        data.extend(chunk)

    samples = np.frombuffer(data, dtype="<i4")
    samples = samples.reshape(BLOCK_FRAMES, CHANNELS)

    # Slots 0-1 are loopback. Slots 2-7 are the six microphones.
    microphones = samples[:, 2:8].astype(np.float64) / 2147483648.0
    return microphones


def capture(trigger=True, threshold=0.02):
    """
    If trigger=True, wait for the first loud sound before recording.
    If trigger=False, start recording immediately.

    Returns three seconds of audio from all six microphones.
    """
    process = start_audio()
    chunks = []
    collected = 0
    triggered = not trigger

    try:
        while collected < TOTAL_FRAMES:
            block = read_block(process.stdout)

            if not triggered:
                levels = np.sqrt(np.mean(block * block, axis=0))

                if float(np.max(levels)) < threshold:
                    continue

                triggered = True
                print("Sound detected. Recording three seconds...")

            chunks.append(block)
            collected += len(block)

    finally:
        stop_audio(process)

    return np.concatenate(chunks, axis=0)[:TOTAL_FRAMES]


def strongest_mono(microphones):
    """Select the microphone with the highest RMS level."""
    levels = np.sqrt(np.mean(microphones * microphones, axis=0))
    selected = int(np.argmax(levels))
    mono = microphones[:, selected]

    print(f"Using microphone {selected + 1}")

    mono = np.clip(mono, -1.0, 1.0)
    return (mono * 32767.0).astype("<i2")


def write_wav(path, samples):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes(samples.astype("<i2").tobytes())


def read_wav(path):
    with wave.open(str(path), "rb") as source:
        if source.getnchannels() != 1:
            raise ValueError(f"{path} is not mono")

        if source.getsampwidth() != 2:
            raise ValueError(f"{path} is not 16-bit PCM")

        if source.getframerate() != RATE:
            raise ValueError(f"{path} is not {RATE} Hz")

        frames = source.readframes(source.getnframes())
        return np.frombuffer(frames, dtype="<i2")


def hz_to_mel(hz):
    return 2595.0 * np.log10(1.0 + hz / 700.0)


def mel_to_hz(mel):
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def make_mel_filterbank():
    frequencies = np.linspace(0, RATE / 2, N_FFT // 2 + 1)

    mel_points = np.linspace(
        hz_to_mel(50),
        hz_to_mel(RATE / 2),
        N_MELS + 2,
    )

    hz_points = mel_to_hz(mel_points)

    filters = np.zeros(
        (N_MELS, len(frequencies)),
        dtype=np.float64,
    )

    for index in range(N_MELS):
        left, center, right = hz_points[index:index + 3]

        rising = (frequencies - left) / (center - left)
        falling = (right - frequencies) / (right - center)

        filters[index] = np.maximum(
            0.0,
            np.minimum(rising, falling),
        )

    return filters


MEL_FILTERS = make_mel_filterbank()


def extract_features(audio):
    """Convert a three-second recording into AI features."""
    audio = np.asarray(audio).reshape(-1)

    if np.issubdtype(audio.dtype, np.integer):
        info = np.iinfo(audio.dtype)
        scale = float(max(abs(info.min), info.max))
        audio = audio.astype(np.float32) / scale
    else:
        audio = audio.astype(np.float32)

    if len(audio) < TOTAL_FRAMES:
        audio = np.pad(audio, (0, TOTAL_FRAMES - len(audio)))
    else:
        audio = audio[:TOTAL_FRAMES]

    # Remove DC offset.
    audio = audio - np.mean(audio)

    frames = np.lib.stride_tricks.sliding_window_view(
        audio,
        FRAME_LENGTH,
    )[::HOP_LENGTH]

    frames = frames * np.hanning(FRAME_LENGTH)

    power = np.abs(
        np.fft.rfft(frames, n=N_FFT, axis=1)
    ) ** 2

    mel_power = power @ MEL_FILTERS.T
    log_mel = 10.0 * np.log10(mel_power + 1e-8)

    edges = np.linspace(
        0,
        len(log_mel),
        TIME_BINS + 1,
        dtype=int,
    )

    pooled = np.stack([
        log_mel[edges[index]:edges[index + 1]].mean(axis=0)
        for index in range(TIME_BINS)
    ])

    return pooled.T.reshape(-1).astype(np.float32)
