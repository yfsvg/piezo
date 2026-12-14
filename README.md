# Project goal:

Mount a piezo contact microphone directly on a quadruped's (or any other legged robot’s) foot to pick up the vibration that travels through the ground at each footstrike, then fuse that signal with IMU and joint-encoder data to predict the terrain features and judge what the ground will actually do under the robot's weight. Silicone soles around each piezo disk to both protect feet and to reduce noise variation.

# Bench setup, files

1. main.py - sampling piezo signals from gp26 at 48 kHZ over USB
2. flash.py - Easy flashing to pico and checking the stream
3. capture.py - live level meter, recording it to a wav
4. record.py - records 5 seconds, then saves a spectrogram (PNG) and a CSV in this folder. In VS Code, pick "record" in Run and Debug

## Pico flashing
There is a vscode launch file named Flash Pico for help without extensions in run and debug. BOOTSEL holding is not needed after first one!

## Recording signal
Either run record.py or use the launch configuration for "record", and then tap on the piezo for 5 seconds. In the repository root there should appear a CSV file cotnaining all of that data and then a PNG file with a matplotlib visualization of it.



# Contact
If you have questions or concerns, dm me at @yefoi on discord, or email me at yifeichengmi@gmail.com