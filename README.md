# AkshiTales 

### Giving every eye a voice

**AkshiTales** is an eye-tracking-based assistive technology system designed to help individuals with limited speech and motor abilities communicate and interact with their computer using only their eyes.

Using a webcam, AkshiTales tracks eye movements, allowing users to select words through sustained gaze, construct sentences and have them spoken aloud. It also extends beyond communication by enabling gaze-based computer control.

---

## Features

### Eye-Controlled Communication
- Select words from an on-screen communication grid using eye gaze.
- Build sentences word by word.
- Speak individual words or entire sentences.
- Delete the last word or clear the sentence.
- Use mouse clicks as an alternative for testing.

### Webcam-Based Eye Tracking
- Tracks iris position using OpenCV and MediaPipe.
- Uses a standard webcam instead of specialized eye-tracking hardware.
- Supports gaze tracking with normalized eye-relative measurements.
- Includes blink tolerance and tracking-loss handling.

### Calibration & Gaze Mapping
- Nine-point calibration system for mapping eye movement to screen coordinates.
- Polynomial-based gaze mapping.
- Smoothing to reduce jitter and improve selection stability.
- Recalibration whenever the user's position or setup changes.

### Gaze-Based Computer Control
- Move the mouse pointer using your gaze.
- Perform click, double-click and right-click actions.
- Scroll up and down.
- Minimize, maximize, restore and close windows.
- Switch between applications.
- Navigate to the desktop and use back-navigation actions.
- Pause gaze control when needed.

### Offline Speech
- Converts selected words and sentences into speech.
- Uses offline text-to-speech through `pyttsx3`.
- Speech runs independently to keep the interface responsive.

### Customizable
- Adjustable dwell time and tracking parameters.
- Customizable word grid and action buttons.
- Configurable gaze-control settings.
- Persistent calibration data.

---

## Tech Stack

| Technology | Purpose |
|---|---|
| Python | Core application logic |
| Tkinter | Graphical user interface |
| OpenCV | Webcam capture and image processing |
| MediaPipe | Facial landmarks and iris tracking |
| NumPy | Gaze mapping and mathematical operations |
| pyttsx3 | Offline text-to-speech |
| PyAutoGUI | Cross-platform computer control fallback |

---

## System Architecture

The application is divided into modular components to separate tracking, interface, selection, speech and system-control logic.

| Module | Responsibility |
|---|---|
| `main.py` | Main controller and application loop |
| `eye_tracker.py` | Webcam processing and eye/iris tracking |
| `gaze_mapper.py` | Maps gaze measurements to screen coordinates |
| `calibration.py` | Calibration interface and coordinate mapping setup |
| `communication_gui.py` | Communication grid, sentence display and gaze cursor |
| `selection_handler.py` | Dwell selection, blink tolerance, locking and cooldown |
| `speech_engine.py` | Offline text-to-speech |
| `mode_menu.py` | Main navigation and mode selection |
| `control_mode.py` | Gaze-based computer interaction |
| `system_actions.py` | Window and system-level actions |
| `settings.py` | Configuration and adjustable parameters |
| `diagnose.py` | Diagnostic utilities |
| `test_speech.py` | Speech engine testing |
| `calibration.json` | Stores calibration data |

---

## How It Works

<details>
<summary><b>1. Eye Tracking</b></summary>

The webcam captures frames, and MediaPipe identifies facial and eye landmarks, including iris position.

The eye tracker extracts normalized iris measurements to estimate the user's gaze direction. Blink and tracking-loss conditions are handled to avoid unnecessary interruptions.
</details>

<details>
<summary><b>2. Calibration</b></summary>

The user follows nine calibration points displayed on the screen.

Calibration data is used to establish a mapping between eye measurements and screen coordinates, enabling the system to estimate where the user is looking.
</details>

<details>
<summary><b>3. Gaze Mapping</b></summary>

A polynomial mapping transforms the extracted eye measurements into screen coordinates.

Smoothing is applied to reduce small fluctuations in gaze position and make interaction more stable.
</details>

<details>
<summary><b>4. Dwell-Based Selection</b></summary>

When the gaze remains on a tile for a predefined duration, a progress indicator fills and the tile is selected.

The system accounts for brief blinks and tracking interruptions. A lock and cooldown mechanism help prevent repeated or unintended selections.
</details>

<details>
<summary><b>5. Communication</b></summary>

Selected words are added to the sentence builder.

Users can speak an individual word, read the complete sentence aloud, delete the last word or clear the sentence.
</details>

<details>
<summary><b>6. Computer Control</b></summary>

In computer-control mode, the user's gaze can be used to interact with the computer through a dedicated control toolbar.

Different interaction modes enable clicking, scrolling and window-management actions.
</details>

---

## Getting Started

### Prerequisites

- Python 3.10+ (a compatible Python environment is recommended)
- Webcam
- Windows recommended for the computer-control functionality
- Internet connection for the initial MediaPipe model download, if required

### Installation

**1. Clone the repository**

```bash
git clone https://github.com/konkona25das/AkshiTales.git
cd AkshiTales
```

**2. Create a virtual environment**

```bash
python -m venv env
```

**3. Activate the virtual environment**

Windows:

```bash
env\Scripts\activate
```

Linux/macOS:

```bash
source env/bin/activate
```

**4. Install dependencies**

```bash
pip install -r requirements.txt
```

**5. Run the application**

```bash
python main.py
```

To force a fresh calibration:

```bash
python main.py --recalibrate
```

---

## Controls

| Control | Action |
|---|---|
| `Esc` | Quit the application |
| `C` | Recalibrate from the main screen |
| Mouse click | Select a communication tile for testing |

### Computer Control Mode

| Action | Function |
|---|---|
| Click | Select and perform a click |
| Double Click | Perform a double-click |
| Right Click | Perform a right-click |
| Scroll Up | Scroll upward |
| Scroll Down | Scroll downward |
| Minimize | Minimize the active window |
| Max / Restore | Toggle window state |
| Close | Close the active window with confirmation |
| Switch | Switch between windows |
| Desktop | Navigate to the desktop |
| Back | Perform back navigation |
| Pause | Temporarily disable gaze control |
| Move Bar | Change toolbar position |
| Menu | Return to the main menu |

---

## Configuration

The adjustable parameters are centralized in `settings.py`.<br>

Some parameters can be modified to adapt the system to different users and environments.<br>

| Parameter | Purpose |
|---|---|
| `DWELL_TIME` | Time required to select a communication tile |
| `GRACE_TIME` | Tolerance for brief gaze interruptions |
| `COOLDOWN_TIME` | Delay between selections |
| `SMOOTHING_ALPHA` | Controls gaze smoothing |
| `BLINK_THRESHOLD` | Helps identify blink-related interruptions |
| `CAMERA_INDEX` | Selects the webcam |
| `WORD_GRID` | Customizes available communication words |
| `ACTION_BUTTONS` | Customizes communication actions |
| `CONTROL_DWELL_TIME` | Dwell duration for computer-control actions |
| `CONTROL_FIXATION_RADIUS_PX` | Fixation tolerance for computer-control selection |

<details>
<summary><b>Tips for customization</b></summary>

- Increase `DWELL_TIME` to reduce accidental word selections.
- Reduce `DWELL_TIME` to make communication faster.
- Adjust `SMOOTHING_ALPHA` if the gaze cursor feels unstable.
- Change `CAMERA_INDEX` if the wrong webcam is selected.
- Modify `WORD_GRID` to adapt the vocabulary to the user's needs.
- Recalibrate if the user changes position or seating arrangement.
</details>

---

## Tips for Better Accuracy

- Use consistent and evenly distributed lighting.
- Avoid strong backlighting.
- Keep the webcam at a comfortable viewing angle.
- Maintain a relatively stable head position.
- Position yourself approximately 50–70 cm from the screen.
- Recalibrate when your seating position changes.
- Use larger communication tiles for easier gaze selection.

<sub>Webcam-based eye tracking is inherently less precise than dedicated eye-tracking hardware. Accuracy can vary depending on lighting, camera quality, head movement and individual differences.</sub>

---

## Project Structure

```text
AkshiTales/
│
├── assets/
├── calibration.json
├── calibration.py
├── communication_gui.py
├── control_mode.py
├── diagnose.py
├── eye_tracker.py
├── eye_tracker_v2.py
├── gaze_mapper.py
├── main.py
├── mode_menu.py
├── requirements.txt
├── selection_handler.py
├── settings.py
├── speech_engine.py
├── system_actions.py
├── test_speech.py
└── README.md
```

---

## Future Scope

- Predictive word suggestions.
- Phrase-based communication.
- User-specific profiles and calibration settings.
- Multi-language speech support.
- Alternative selection mechanisms such as blink-to-confirm.

---

## Motivation

Communication and digital interaction should not be restricted by physical limitations.<br>

AkshiTales explores how accessible computer vision and software can transform an ordinary webcam into an alternative communication and interaction interface.<br>

The goal is to make communication and everyday computer interaction more accessible through an affordable, software-based approach.<br>

---

## Limitations

- Tracking performance depends on camera quality, lighting and user positioning.
- Webcam-based gaze estimation may not provide the precision of dedicated eye-tracking devices.
- Calibration may need to be repeated periodically.
- AkshiTales is an experimental assistive technology project and is not a substitute for professionally assessed assistive communication equipment.
