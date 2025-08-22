# pip install pyttsx3
import pyttsx3
from pathlib import Path

def synth_to_wav(text: str, out_path="voice.wav"):
    engine = pyttsx3.init()
    engine.setProperty('rate', 170)   # velocidade
    engine.setProperty('volume', 1.0) # volume
    engine.save_to_file(text, out_path)
    engine.runAndWait()
    return Path(out_path)
