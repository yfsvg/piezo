# Live scrolling spectrogram of the piezo
# Time goes left to right, frequency goes bottom to top, brighter is stronger
#
# One time setup:  .venv/bin/python -m pip install numpy matplotlib
# Run:             .venv/bin/python spectrogram.py

import argparse
import threading
from collections import deque

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation

from capture import SAMPLE_RATE, openPico, readBlocks

WINDOW_SIZE = 1024 # samples per FFT, 21 ms. Bigger = sharper frequencies but blurrier time
STEP_SIZE = WINDOW_SIZE // 2 # each window overlaps half of the last one
SECONDS_SHOWN = 5

# Anything at MIN_DB or under is black, anything at MAX_DB or over is the brightest
MIN_DB = -90
MAX_DB = -30

COLUMNS = SECONDS_SHOWN * SAMPLE_RATE // STEP_SIZE # one column per FFT
ROWS = WINDOW_SIZE // 2 + 1 # one row per frequency

# Fades the ends of each window to 0. Without this the cut off edges look like extra frequencies
fade = np.hanning(WINDOW_SIZE)

waitingBlocks = deque() # blocks that were read but not drawn yet
picture = np.full((ROWS, COLUMNS), float(MIN_DB))
leftoverSamples = np.array([]) # the end of the last block, needed for the next overlap
lastBlockNumber = 0



# Runs in its own thread so that slow drawing never makes us lose data
def keepReading(pico):
    try:
        for block in readBlocks(pico):
            waitingBlocks.append(block)
    except SystemExit as error:
        print(error)



# One window of signal in, how strong each frequency is out
def getFrequencyStrengths(window):
    centered = window - window.mean() # removes the 1.65V bias
    fft = np.fft.rfft(centered * fade)
    strengths = np.abs(fft) * 4 / WINDOW_SIZE # turns it back into ADC units

    # dB because the quiet parts would be invisible otherwise. 0 dB is the biggest possible wave
    return 20 * np.log10(strengths / 2048 + 1e-9) # the 1e-9 is so it never does log(0)



# matplotlib calls this about 20 times a second
def updatePicture(frame):
    global picture, leftoverSamples, lastBlockNumber

    while len(waitingBlocks) > 0:
        blockNumber, samples = waitingBlocks.popleft()

        # If a block got lost, don't connect the two sides of the gap. It would look like a tap
        if blockNumber != lastBlockNumber + 1:
            leftoverSamples = np.array([])
        lastBlockNumber = blockNumber

        signal = np.concatenate([leftoverSamples, samples])
        newColumns = []

        while len(signal) >= WINDOW_SIZE:
            newColumns.append(getFrequencyStrengths(signal[:WINDOW_SIZE]))
            signal = signal[STEP_SIZE:]

        leftoverSamples = signal

        # Scroll: drop the oldest columns on the left, add the new ones on the right
        stillVisible = picture[:, len(newColumns):]
        picture = np.column_stack([stillVisible] + newColumns)

    image.set_data(picture)
    return [image]




parser = argparse.ArgumentParser()
parser.add_argument("--port", help="for example /dev/cu.usbmodem1101")
args = parser.parse_args()

pico = openPico(args.port)
readingThread = threading.Thread(target=keepReading, args=[pico], daemon=True)
readingThread.start()


# window setup
figure, axes = plt.subplots(figsize=(10, 5))
image = axes.imshow(
    picture,
    origin="lower",
    aspect="auto",
    cmap="magma",
    vmin=MIN_DB,
    vmax=MAX_DB,
    extent=[-SECONDS_SHOWN, 0, 0, SAMPLE_RATE / 2000] # left, right, bottom, top (kHz)
)

axes.set_title("Piezo spectrogram")
axes.set_xlabel("seconds ago")
axes.set_ylabel("frequency (kHz)")
figure.colorbar(image, label="strength (dB)")

# has to be saved to a variable or python deletes it and the picture never moves
animation = FuncAnimation(figure, updatePicture, interval=50, blit=True, cache_frame_data=False)
plt.show()
