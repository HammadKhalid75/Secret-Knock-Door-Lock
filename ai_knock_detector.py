#!/usr/bin/env python3
"""
Microphone-only AI secret-knock detector with LED indication.

GPIO13 -> red LED through 330 ohms   = locked
GPIO12 -> green LED through 330 ohms = unlocked

Requires:
- Working ReSpeaker driver and active codec heartbeat
- ~/knock_audio.py containing extract_features()
- Trained ~/knock_model.joblib
- python3-gpiozero and python3-lgpio
"""

import os
import subprocess
import time
import wave
from pathlib import Path

import joblib
import numpy as np

# Use lgpio for Raspberry Pi 5 GPIO support.
os.environ.setdefault("GPIOZERO_PIN_FACTORY", "lgpio")
from gpiozero import LED

# The feature extraction must be identical to training.
from knock_audio import extract_features


# --------------------------- Settings ---------------------------

RATE = 16000
CHANNELS = 8
RECORD_SECONDS = 3.0

DEVICE = "hw:CARD=seeed8micpio,DEV=0"

# A recording starts when the strongest microphone exceeds this RMS level.
TRIGGER_LEVEL = 0.02

# Secret score required to accept the knock.
AI_CONFIDENCE = 0.80

MODEL_PATH = Path.home() / "knock_model.joblib"
ATTEMPT_DIR = Path.home() / "knock-attempts"
ATTEMPT_DIR.mkdir(parents=True, exist_ok=True)

# 100 ms blocks: 1600 frames × 8 channels × 4 bytes per sample.
BLOCK_FRAMES = 1600
BLOCK_BYTES = BLOCK_FRAMES * CHANNELS * 4
TOTAL_FRAMES = int(RATE * RECORD_SECONDS)

# BCM GPIO numbers, not physical pin numbers.
red_led = LED(13)
green_led = LED(12)


# ------------------------ LED indication ------------------------

def show_locked():
    """Red on and green off."""
    green_led.off()
    red_led.on()


def show_unlocked():
    """Green on and red off."""
    red_led.off()
    green_led.on()


# --------------------------- Audio ------------------------------

def read_exact(stream, byte_count):
    """Read exactly byte_count bytes or raise an error."""
    parts = []
    remaining = byte_count

    while remaining:
        chunk = stream.read(remaining)
        if not chunk:
            raise RuntimeError("Audio stream ended unexpectedly.")
        parts.append(chunk)
        remaining -= len(chunk)

    return b"".join(parts)


def start_audio():
    """Start our own eight-channel raw audio stream."""
    command = [
        "arecord",
        "-D", DEVICE,
        "-f", "S32_LE",
        "-c", str(CHANNELS),
        "-r", str(RATE),
        "-t", "raw",
    ]

    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
    )

    return process


def stop_audio(process):
    """Stop only the arecord process owned by this script."""
    if process is None:
        return

    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)

    if process.stdout is not None:
        process.stdout.close()


def capture_attempt():
    """
    Wait for a loud sound, then return three seconds of six-microphone audio.

    Returned array shape:
        (48000, 6)

    ALSA slots 0 and 1 are playback loopback and are discarded.
    Slots 2 through 7 are the six microphones.
    """
    process = start_audio()
    recorded_blocks = []
    recorded_frames = 0
    triggered = False

    try:
        while True:
            raw = read_exact(process.stdout, BLOCK_BYTES)

            samples = np.frombuffer(raw, dtype="<i4")

            expected_samples = BLOCK_FRAMES * CHANNELS
            if samples.size != expected_samples:
                raise RuntimeError("Incomplete audio block received.")

            samples = samples.reshape(BLOCK_FRAMES, CHANNELS)

            # Keep only the six microphones and normalize S32_LE audio.
            microphones = (
                samples[:, 2:8].astype(np.float64) / 2147483648.0
            )

            if not triggered:
                block_rms = np.sqrt(
                    np.mean(microphones * microphones, axis=0)
                )
                strongest_rms = float(np.max(block_rms))

                if strongest_rms < TRIGGER_LEVEL:
                    continue

                triggered = True
                print("Sound detected. Recording three seconds...")

            # Include the block containing the triggering sound.
            recorded_blocks.append(microphones)
            recorded_frames += microphones.shape[0]

            if recorded_frames >= TOTAL_FRAMES:
                break

    finally:
        stop_audio(process)

    recording = np.concatenate(recorded_blocks, axis=0)
    return recording[:TOTAL_FRAMES]


def strongest_mono(microphones):
    """Select the microphone with the highest RMS over the recording."""
    rms_values = np.sqrt(
        np.mean(microphones * microphones, axis=0)
    )

    microphone_index = int(np.argmax(rms_values))
    mono = microphones[:, microphone_index].copy()

    print(f"Using microphone {microphone_index + 1}")
    return mono


def write_wav(path, samples):
    """Save a mono attempt as a 16-bit PCM WAV file."""
    samples = np.asarray(samples, dtype=np.float64)
    samples = np.clip(samples, -1.0, 1.0)

    pcm16 = (samples * 32767.0).astype("<i2")

    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(RATE)
        wav_file.writeframes(pcm16.tobytes())


# --------------------------- AI model ---------------------------

print(f"Loading model: {MODEL_PATH}")
model = joblib.load(MODEL_PATH)

model_classes = list(model.classes_)
if 1 not in model_classes:
    raise RuntimeError(
        f"The model does not contain numeric secret label 1. "
        f"Classes found: {model_classes}"
    )

secret_column = model_classes.index(1)


def classify(audio):
    """Return the model's secret-knock score."""
    features = extract_features(audio)
    features = np.asarray(features).reshape(1, -1)

    probabilities = model.predict_proba(features)[0]
    return float(probabilities[secret_column])


# --------------------------- Main loop --------------------------

print("\nAI knock detector with LED indication is listening.")
print(f"Required secret score: {AI_CONFIDENCE}")
print("Red LED = locked; green LED = unlocked.")
print("Every attempt will be saved as a WAV file.")
print("Press Ctrl+C to stop.\n")

# Start in the locked indication state.
show_locked()

try:
    while True:
        try:
            # 1. Wait for a sound and record three seconds.
            microphones = capture_attempt()

            # 2. Select the clearest microphone.
            mono = strongest_mono(microphones)

            # 3. Calculate the secret-knock score.
            score = classify(mono)
            print(f"\nSecret-knock score: {score:.4f}")

            # 4. Save every classified attempt.
            attempt_path = (
                ATTEMPT_DIR
                / f"attempt_{time.time_ns()}_score_{score:.4f}.wav"
            )
            write_wav(attempt_path, mono)
            print(f"Recording saved: {attempt_path}")

            # 5. Apply the decision and update the LEDs.
            if score >= AI_CONFIDENCE:
                print("RESULT: SECRET KNOCK DETECTED")
                print("STATE: UNLOCKED — green LED on")
                show_unlocked()
            else:
                print("RESULT: OTHER SOUND / REJECTED")
                print("STATE: LOCKED — red LED on")
                show_locked()

            print("\nListening again...")

        except Exception as error:
            # A failed attempt must not leave the green LED on.
            show_locked()
            print(f"\nERROR: {error}")
            print("STATE: LOCKED — red LED on")
            print("Retrying in one second...\n")
            time.sleep(1)

except KeyboardInterrupt:
    print("\nStopping detector.")
    show_locked()
    print("Final state: LOCKED — red LED on")
