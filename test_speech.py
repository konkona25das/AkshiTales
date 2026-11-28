import pyttsx3

engine = pyttsx3.init("sapi5")

engine.setProperty("rate", 150)
engine.setProperty("volume", 1.0)

voices = engine.getProperty("voices")

print("Available voices:")

for i, voice in enumerate(voices):
    print(i, voice.name)

engine.say("Hello! Welcome to akshiTales.")
engine.runAndWait()

engine.say("I want water.")
engine.runAndWait()

print("Speech test completed.")