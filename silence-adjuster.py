#!/usr/bin/env python3
"""
Silence Adjuster Script

This script takes an mp3 file, detects silences between sentences, and replaces them
with random durations of silence between specified lower and upper limits.

Usage:
    python silence_adjuster.py input.mp3 output.mp3 lower_limit upper_limit

Arguments:
    input.mp3    - Path to the input MP3 file
    output.mp3   - Path to save the output MP3 file
    lower_limit  - Minimum silence duration in seconds (float)
    upper_limit  - Maximum silence duration in seconds (float)
"""

import sys
import os
import random
from pydub import AudioSegment
from pydub.silence import detect_silence

def adjust_silences(input_file, output_file, min_silence, max_silence):
    """
    Detects silences in an MP3 file and replaces them with random durations
    between min_silence and max_silence.
    
    Args:
        input_file (str): Path to input MP3 file
        output_file (str): Path to save output MP3 file
        min_silence (float): Minimum silence duration in seconds
        max_silence (float): Maximum silence duration in seconds
    """
    # Convert seconds to milliseconds
    min_silence_ms = int(min_silence * 1000)
    max_silence_ms = int(max_silence * 1000)
    
    # Load the audio file
    print(f"Loading audio file: {input_file}")
    audio = AudioSegment.from_mp3(input_file)
    
    # Define silence threshold (adjust as needed for your audio)
    silence_threshold = -40  # dB
    min_silence_length = 500  # ms
    
    # Detect silences
    print("Detecting silences...")
    silences = detect_silence(
        audio,
        min_silence_len=min_silence_length,
        silence_thresh=silence_threshold
    )
    
    print(f"Found {len(silences)} silences")
    
    # Create a new audio file with adjusted silences
    result = AudioSegment.empty()
    last_end = 0
    
    for i, (start, end) in enumerate(silences):
        # Add audio segment before the silence
        result += audio[last_end:start]
        
        # Create a random silence duration
        random_silence_duration = random.uniform(min_silence_ms, max_silence_ms)
        print(f"Silence {i+1}: Original duration={end-start}ms, New duration={random_silence_duration}ms")
        
        # Add the new silence
        silence = AudioSegment.silent(duration=random_silence_duration)
        result += silence
        
        # Update the last_end position
        last_end = end
    
    # Add the remaining audio after the last silence
    if last_end < len(audio):
        result += audio[last_end:]
    
    # Export the result
    print(f"Exporting modified audio to: {output_file}")
    result.export(output_file, format="mp3")
    print("Done!")

def main():
    # Check command line arguments
    if len(sys.argv) != 5:
        print("Usage: python silence_adjuster.py input.mp3 output.mp3 lower_limit upper_limit")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2]
    
    try:
        min_silence = float(sys.argv[3])
        max_silence = float(sys.argv[4])
    except ValueError:
        print("Error: Lower and upper limits must be numbers")
        sys.exit(1)
    
    # Validate inputs
    if not os.path.exists(input_file):
        print(f"Error: Input file '{input_file}' does not exist")
        sys.exit(1)
        
    if min_silence < 0 or max_silence < 0:
        print("Error: Silence limits cannot be negative")
        sys.exit(1)
        
    if min_silence > max_silence:
        print("Error: Lower limit cannot be greater than upper limit")
        sys.exit(1)
    
    # Process the file
    adjust_silences(input_file, output_file, min_silence, max_silence)

if __name__ == "__main__":
    main()
