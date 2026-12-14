# Piezo code, breadboard wiring process + images in readme!

import struct
import sys

from machine import ADC, Pin, mem32
from rp2 import DMA
from uctypes import addressof

SAMPLE_RATE = 48000
SAMPLES_PER_BLOCK = 2048
BYTES_PER_BLOCK = SAMPLES_PER_BLOCK * 2 
MARKER = b"\xff\xffPZ" 

# ADC register addresses from the RP2040 datasheet
ADC_CONTROL = 0x4004C000
ADC_FIFO_CONTROL = 0x4004C008
ADC_FIFO = 0x4004C00C
ADC_DIVIDER = 0x4004C010






# ADC setup
Pin(23, Pin.OUT, value=1) # Reduce noise
ADC(Pin(26))

mem32[ADC_CONTROL] = 1 # on, input 0 (GP26)
mem32[ADC_FIFO_CONTROL] = 1 << 24 | 1 << 3 | 1 # gives every sample to the DMA
mem32[ADC_DIVIDER] = (48000000 // SAMPLE_RATE - 1) << 8 # ADC clock is 48 MHz




# Two buffers, one fills up while the other one gets sent
# dma needs each one to start at a multiple of 4096 so make extra room and skip to the first multiple
memory = bytearray(BYTES_PER_BLOCK * 3)
start = -addressof(memory) % BYTES_PER_BLOCK
memoryWindow = memoryview(memory)

buffers = [
    memoryWindow[start : start + BYTES_PER_BLOCK],
    memoryWindow[start + BYTES_PER_BLOCK : start + BYTES_PER_BLOCK * 2]
]

blocksFilled = [0] # in a list so the interrupt can change it without making new memory

def onBufferFilled(channel):
    blocksFilled[0] += 1






# DMA setup
# DMA copies samples into memory without the CPU. Each channel fills its own buffer, then starts the other one
channels = [DMA(), DMA()]

for i in range(2):
    otherChannel = channels[1 - i]

    settings = channels[i].pack_ctrl(
        size=1,
        inc_read=False,
        ring_sel=True,
        ring_size=12,
        treq_sel=36,
        chain_to=otherChannel.channel,
        irq_quiet=False
    )

    channels[i].irq(onBufferFilled, hard=True)
    channels[i].config(
        read=ADC_FIFO,
        write=buffers[i],
        count=SAMPLES_PER_BLOCK,
        ctrl=settings,
        trigger=(i == 0) 
    )








# USB messge
packet = bytearray(8 + BYTES_PER_BLOCK)
packet[:4] = MARKER
packetSamples = memoryview(packet)[8:]

lastBlockSent = 0
led = Pin(25, Pin.OUT, value=1) # on while sampling

mem32[ADC_CONTROL] = 1 << 3 | 1 # start sampling



# primary loop
try:
    while True:
        blockNumber = blocksFilled[0]
        if blockNumber == lastBlockSent:
            continue

        packetSamples[:] = buffers[(blockNumber - 1) % 2]
        if blocksFilled[0] != blockNumber:
            continue

        struct.pack_into("<I", packet, 4, blockNumber)
        sys.stdout.buffer.write(packet)
        lastBlockSent = blockNumber

finally:
    mem32[ADC_CONTROL] = 0
    for channel in channels:
        channel.close()
    led.off()
