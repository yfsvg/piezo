# Puts main.py on the pico, then prints the piezo readings
# If the pico is in BOOTSEL mode it installs MicroPython first
#
# python3 flash.py
# python3 flash.py --uf2 FILE    uses a MicroPython file you already downloaded
#
# The first run makes a .venv folder for the libraries, since Homebrew's python blocks normal pip3 installs




import argparse
import glob
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

PROJECT_FOLDER = Path(__file__).resolve().parent
VENV_FOLDER = PROJECT_FOLDER / ".venv"
PICO_DRIVE = Path("/Volumes/RPI-RP2") # only exists in BOOTSEL mode
MICROPYTHON_URL = "https://micropython.org/resources/firmware/RPI_PICO-20260824-v1.29.0.uf2"

# These have to match main.py
SAMPLES_PER_BLOCK = 2048
MARKER = b"\xff\xffPZ"

BOOTSEL_HELP = """No Pico found. If it is new, or has other firmware on it:
  1. Unplug it.
  2. Hold the white BOOTSEL button while you plug it back in, then let go.
If nothing happens, the USB cable is probably charge-only, so try another one."""







# installs whatever is missing into .venv, then restarts the file that called this inside of it
def useVenv(*extraPackages):
    venvPython = VENV_FOLDER / "bin" / "python"
    if not venvPython.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV_FOLDER)], check=True)

    # This file keeps a list of what is already installed
    installedList = VENV_FOLDER / "ready"
    installed = set()
    if installedList.exists():
        installed = set(installedList.read_text().split())

    needed = {"mpremote", "pyserial", *extraPackages}
    missing = needed - installed

    if len(missing) > 0:
        print(f"[INFO] First run: installing {', '.join(sorted(missing))} into .venv ...")
        subprocess.run([str(venvPython), "-m", "pip", "install", "-q", *missing], check=True)
        installedList.write_text("\n".join(installed | missing))

    if Path(sys.prefix) != VENV_FOLDER:
        os.execv(venvPython, [str(venvPython), *sys.argv])



# Catches typos before they get to the pico
def checkMainForTypos(mainPath):
    code = ""
    if mainPath.exists():
        code = mainPath.read_text()

    if code.strip() == "":
        sys.exit("[ERROR] main.py is empty. Finish typing it first.")

    try:
        compile(code, "main.py", "exec")
    except SyntaxError as error:
        badLine = (error.text or "").strip()
        sys.exit(f"[ERROR] main.py line {error.lineno} has a typo: {error.msg}\n    {badLine}")



def findPorts():
    return glob.glob("/dev/cu.usbmodem*")

def picoIsConnected():
    return PICO_DRIVE.exists() or len(findPorts()) > 0

def picoHasRestarted():
    return not PICO_DRIVE.exists() and len(findPorts()) > 0



# Keeps checking until isReady() is true. Returns false if it takes too long
def waitUntil(isReady, maxSeconds):
    endTime = time.time() + maxSeconds

    while time.time() < endTime:
        if isReady():
            return True
        time.sleep(0.3)

    return False



def downloadMicroPython():
    fileName = MICROPYTHON_URL.split("/")[-1]
    finalPath = VENV_FOLDER / fileName

    if not finalPath.exists():
        print(f"[INFO] Downloading {fileName} from micropython.org ...")

        # Different name until it finishes, so a half downloaded file never gets used
        partPath = finalPath.with_suffix(".part")
        subprocess.run(["curl", "-fL", "--progress-bar", "-o", str(partPath), MICROPYTHON_URL], check=True)
        partPath.rename(finalPath)

    return finalPath



def installMicroPython(uf2Path):
    if uf2Path is None:
        uf2Path = downloadMicroPython()

    firmware = uf2Path.read_bytes()
    if firmware[:4] != b"UF2\n":
        sys.exit(f"[ERROR] {uf2Path} is not a UF2 file.")

    print("[INFO] Copying MicroPython to the Pico ...")
    try:
        with open(PICO_DRIVE / "firmware.uf2", "wb") as file:
            file.write(firmware)
            file.flush()
            os.fsync(file.fileno())
    except PermissionError:
        sys.exit("[ERROR] macOS blocked the Pico drive. Allow it in System Settings > "
                 "Privacy & Security > Files and Folders, then run this again.")
    except OSError:
        pass # the pico restarts as soon as it has the whole file, which can look like an error

    if not waitUntil(picoHasRestarted, 20):
        sys.exit("[ERROR] The Pico did not come back after the copy. Try the BOOTSEL steps again.")

    time.sleep(1)
    print("[INFO] MicroPython is installed.")



def uploadMain(mainPath, port):
    print(f"[INFO] Uploading main.py to {port} ...")

    result = subprocess.run([
        sys.executable, "-m", "mpremote", "connect", port,
        "fs", "cp", str(mainPath), ":main.py",
        "+", "reset"
    ])

    if result.returncode != 0:
        sys.exit("ERROR, Flash failed. Close if there is a serial monitor open, check if micropython is already here and then use bootsel mode")



# Listens for 3 seconds and prints the real sample rate
def checkStream(port):
    import serial # only exists inside of .venv, so it can't be at the top

    time.sleep(2) # let it restart
    if not waitUntil(findPorts, 15):
        sys.exit("[ERROR] The Pico did not come back after the restart. Unplug it and plug it in again.")

    # The name can change after a restart
    if port not in findPorts():
        port = findPorts()[0]

    print("[INFO] Checking the stream ...")
    buffer = bytearray()
    blockNumbers = []
    arrivalTimes = []

    with serial.Serial(port, timeout=1) as pico:
        endTime = time.time() + 3

        while time.time() < endTime:
            buffer += pico.read(1024)

            while True:
                start = buffer.find(MARKER)
                if start == -1 or len(buffer) < start + 8:
                    break

                blockNumbers.append(struct.unpack_from("<I", buffer, start + 4)[0])
                arrivalTimes.append(time.time())
                del buffer[:start + 8]

    if len(blockNumbers) < 10:
        sys.exit("[ERROR] main.py was uploaded but the Pico is not streaming. To see its error, run:\n"
                 "  .venv/bin/python -m mpremote run main.py")


    blocksSent = blockNumbers[-1] - blockNumbers[0]
    secondsPassed = arrivalTimes[-1] - arrivalTimes[0]
    sampleRate = blocksSent * SAMPLES_PER_BLOCK / secondsPassed
    blocksLost = blocksSent + 1 - len(blockNumbers)

    print(f"[INFO] Working: about {sampleRate:,.0f} samples per second, {blocksLost} blocks lost.")
    return port



# Turns this program into capture.py, which prints until ctrl+c
def showReadings(port):
    sys.stdout.flush()
    capturePath = PROJECT_FOLDER / "capture.py"
    os.execv(sys.executable, [sys.executable, str(capturePath), "--port", port, "live"])




# Only runs when you run this file, record.py imports useVenv from here
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--uf2", type=Path)
    parser.add_argument("--port", help="only needed if several boards are plugged in")
    args = parser.parse_args()

    mainPath = PROJECT_FOLDER / "main.py"
    checkMainForTypos(mainPath)
    useVenv()

    if not picoIsConnected():
        print(BOOTSEL_HELP)
        print("Waiting for Pico")
        if not waitUntil(picoIsConnected, 120):
            sys.exit("ERORR: No pico attached")


    if PICO_DRIVE.exists():
        installMicroPython(args.uf2)

    port = args.port
    if port is None:
        ports = findPorts()
        if len(ports) > 1:
            sys.exit("Error, several boards are plugged in.")
        port = ports[0]

    uploadMain(mainPath, port)
    port = checkStream(port)
    showReadings(port)
