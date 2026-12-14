# Reads the piezo data coming from the pico. The other files use these functions too
#
# .venv/bin/python capture.py live: prints readings
# .venv/bin/python capture.py record gravel 3, saves 3 seconds as wav
# .venv/bin/python capture.py record gravel 3 --csv, saves a csv too




import argparse
import array
import csv
import glob
import math
import struct
import sys
import time
import wave
from pathlib import Path

import serial

# These three have to match main.py
SAMPLE_RATE = 48000
SAMPLES_PER_BLOCK = 2048
MARKER = b"\xff\xffPZ"

BYTES_PER_PACKET = 8 + SAMPLES_PER_BLOCK * 2 # marker + block number + samples
BLOCKS_PER_READING = 3 # prints about 8 readings a second



def openPico(port):
    if port is None:
        ports = glob.glob("/dev/cu.usbmodem*")
        if len(ports) == 0:
            sys.exit("[ERROR] No Pico found. Plug it in with a data cable, or pass --port.")
        port = ports[0]

    try:
        return serial.Serial(port, timeout=2, exclusive=True)
    except serial.SerialException as error:
        sys.exit(f"[ERROR] {error}\nIf something else is reading the Pico, stop it first "
                 "(ctrl+c in its terminal, or close the spectrogram window).")




# gives back (block number, samples) one block at a time, forever
def readBlocks(pico):
    buffer = bytearray()

    while True:
        newData = pico.read(4096)
        buffer += newData

        # taking out every full packet that is in the buffer right now
        while True:
            start = buffer.find(MARKER)
            end = start + BYTES_PER_PACKET
            if start == -1 or len(buffer) < end:
                break

            blockNumber = struct.unpack_from("<I", buffer, start + 4)[0]
            samples = array.array("H", buffer[start + 8 : end])
            del buffer[:end]

            # Anything over 4095 means bytes got lost and this block is garbage
            if max(samples) <= 4095:
                yield blockNumber, samples

        if len(newData) == 0 or len(buffer) > BYTES_PER_PACKET * 3:
            sys.exit("[ERROR] The Pico isn't streaming. Run: python3 flash.py")









# bias is the resting level, peak is the furthest the signal got from it
def getBiasAndPeak(samples):
    bias = sum(samples) / len(samples)
    peak = max(max(samples) - bias, bias - min(samples))
    return bias, peak



def printReading(blockNumber, samples):
    seconds = blockNumber * SAMPLES_PER_BLOCK / SAMPLE_RATE
    bias, peak = getBiasAndPeak(samples)
    bar = "#" * int(peak * 40 / 2048)

    print(f"{seconds:7.2f} s  bias {bias:4.0f}  min {min(samples):4}  "
          f"max {max(samples):4}  peak {peak:4.0f}  {bar}", flush=True)




def showLive(pico):
    print("Tap near the piezo. Ctrl+C to stop.")
    recentSamples = array.array("H")

    for blockNumber, samples in readBlocks(pico):
        recentSamples.extend(samples)

        if len(recentSamples) == SAMPLES_PER_BLOCK * BLOCKS_PER_READING:
            printReading(blockNumber, recentSamples)
            recentSamples = array.array("H")





# records for this many seconds and returns the raw samples
def recordSamples(pico, seconds):
    blocksNeeded = math.ceil(seconds * SAMPLE_RATE / SAMPLES_PER_BLOCK)
    blocksRecorded = 0
    firstBlockNumber = None
    allSamples = array.array("H")

    pico.reset_input_buffer() # throw away anything from before
    print(f"Recording for {seconds:g} s...", flush=True)

    for blockNumber, samples in readBlocks(pico):
        if firstBlockNumber is None:
            firstBlockNumber = blockNumber

        allSamples.extend(samples)
        blocksRecorded += 1

        if blocksRecorded % BLOCKS_PER_READING == 0:
            recentSamples = allSamples[-SAMPLES_PER_BLOCK * BLOCKS_PER_READING:]
            printReading(blockNumber - firstBlockNumber + 1, recentSamples)

        if blocksRecorded == blocksNeeded:
            break

    blocksLost = blockNumber - firstBlockNumber + 1 - blocksRecorded
    allSamples = allSamples[:int(seconds * SAMPLE_RATE)]



    bias, peak = getBiasAndPeak(allSamples)
    print(f"Bias {bias:.0f} (should be near 2048), peak {peak:.0f}")

    if blocksLost > 0:
        print(f"[WARNING] {blocksLost} blocks were lost, so this clip has gaps. Record it again.")
    if min(allSamples) == 0 or max(allSamples) == 4095:
        print("[WARNING] The signal hit the ADC's limit, so the loudest part is cut off.")

    return allSamples










def saveCsv(path, samples):
    with open(path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["time_s", "adc"])

        for i in range(len(samples)):
            writer.writerow([f"{i / SAMPLE_RATE:.6f}", samples[i]])
def saveWav(path, samples):
    bias, peak = getBiasAndPeak(samples)
    audio = array.array("h")

    for sample in samples:
        # Audio is centered on 0 and 16 bit, but the ADC is centered on the bias and 12 bit
        value = round((sample - bias) * 16)
        audio.append(max(-32768, min(32767, value)))

    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(audio.tobytes())




def recordToFiles(pico, label, seconds, wantsCsv):
    samples = recordSamples(pico, seconds)

    folder = Path(__file__).parent / "recordings"
    folder.mkdir(exist_ok=True)

    timestamp = time.strftime("%Y%m%d-%H%M%S")
    wavPath = folder / f"{label.replace(' ', '-')}_{timestamp}.wav"

    saveWav(wavPath, samples)
    if wantsCsv:
        saveCsv(wavPath.with_suffix(".csv"), samples)


    print(f"Saved {wavPath}")








if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", help="for example /dev/cu.usbmodem1101")

    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("live")

    recordCommand = commands.add_parser("record")
    recordCommand.add_argument("label", help="terrain name, for example gravel")
    recordCommand.add_argument("seconds", type=float)
    recordCommand.add_argument("--csv", action="store_true")

    args = parser.parse_args()

    with openPico(args.port) as pico:
        try:
            if args.command == "live":
                showLive(pico)
            else:
                recordToFiles(pico, args.label, args.seconds, args.csv)
        except KeyboardInterrupt:
            print()
