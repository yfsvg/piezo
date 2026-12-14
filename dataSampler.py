# Zooms in on one part of a recording that is already saved, so the pico doesn't need to be plugged in
# Pick the file and the time with the settings below

from pathlib import Path

from flash import useVenv

useVenv("numpy", "matplotlib")

import matplotlib.pyplot as plt
import numpy as np

FILE_NAME = "recording_20261213-182845.csv"
SAMPLE_RATE = 48000 # has to match main.py

MAX_FREQ = 6 # in khz
TIME_START = 2.15 # in sec
TIME_END = 2.17
WINDOW_SIZE = 512 # samples per FFT, smaller than in record.py because we're zoomed in on time
STEP_SIZE = 16
MIN_DB = -90
MAX_DB = -30




path = Path(__file__).resolve().parent / FILE_NAME
samples = np.loadtxt(path, delimiter=",", skiprows=1, usecols=1)
signal = (samples - samples.mean()) / 1024
times = np.arange(len(signal)) / SAMPLE_RATE

figure, (waveAxes, frequencyAxes) = plt.subplots(2, 1, sharex=True, figsize=(10, 7), layout="constrained")



# Raw ADC wave
visible = (times >= TIME_START) & (times <= TIME_END)

waveAxes.plot(times[visible], samples[visible], linewidth=0.8)
waveAxes.set_title(path.stem)
waveAxes.set_ylabel("ADC reading")









# Spectrogram drawing
paddedSignal = np.pad(signal, WINDOW_SIZE // 2)

spectrum, frequencies, columnTimes, image = frequencyAxes.specgram(
    paddedSignal,
    NFFT = WINDOW_SIZE,
    noverlap = WINDOW_SIZE - STEP_SIZE,
    Fs = SAMPLE_RATE / 1000,
    mode = "magnitude",
    scale = "dB",
    cmap = "magma",
    vmin = MIN_DB,
    vmax = MAX_DB,
    xextent = (0, len(signal) / SAMPLE_RATE)
)




frequencyAxes.set_xlim(TIME_START, TIME_END)
frequencyAxes.set_ylim(0, MAX_FREQ)
frequencyAxes.set_xlabel("Seconds")
frequencyAxes.set_ylabel("frequency, khz")
figure.colorbar(image, ax=frequencyAxes, label="strength (dB)")

plt.show()
