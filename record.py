# Records 5 seconds of the piezo, then saves a spectrogram picture and a CSV in this folder
# Run with python3 record.py, or pick "record" in run and debug

import argparse
import time
from pathlib import Path

from flash import useVenv

useVenv("numpy", "matplotlib") # restarts this file with these installed, so it has to be before the other imports

import matplotlib
import numpy as np

matplotlib.use("Agg") # draws to a file instead of opening a window
import matplotlib.pyplot as plt

from capture import SAMPLE_RATE, openPico, recordSamples, saveCsv

SECONDS = 5

# Same as spectrogram.py so the pictures can be compared
WINDOW_SIZE = 1024 # samples per FFT
MIN_DB = -90
MAX_DB = -30



def saveSpectrogram(path, samples):
    signal = np.array(samples, dtype=float)
    signal = (signal - signal.mean()) / 1024 # removes the bias, and makes 0 dB the biggest possible wave

    figure, axes = plt.subplots(figsize=(10, 5))

    # specgram cuts the signal into windows and does an FFT on each one
    spectrum, frequencies, times, image = axes.specgram(
        signal,
        NFFT=WINDOW_SIZE,
        noverlap=WINDOW_SIZE // 2,
        Fs=SAMPLE_RATE,
        mode="magnitude",
        scale="dB",
        cmap="magma",
        vmin=MIN_DB,
        vmax=MAX_DB
    )

    axes.yaxis.set_major_formatter(lambda hz, position: f"{hz / 1000:g}")
    axes.set_title(path.stem)
    axes.set_xlabel("time (s)")
    axes.set_ylabel("frequency (kHz)")
    figure.colorbar(image, label="strength (dB)")
    figure.savefig(path, dpi=150)




parser = argparse.ArgumentParser()
parser.add_argument("--port", help="for example /dev/cu.usbmodem1101")
args = parser.parse_args()

with openPico(args.port) as pico:
    samples = recordSamples(pico, SECONDS)

folder = Path(__file__).resolve().parent
name = "recording_" + time.strftime("%Y%m%d-%H%M%S")

saveCsv(folder / f"{name}.csv", samples)
saveSpectrogram(folder / f"{name}.png", samples)
print(f"Saved {name}.csv and {name}.png in {folder}")
