"""Central configuration for akshiTales.

Every tunable value lives here so nothing is hardcoded in the other modules.
"""

# ---------------------------------------------------------------- camera
CAMERA_INDEX = 0
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
SHOW_CAMERA_PREVIEW = True          # small OpenCV debug window

# ------------------------------------------------------------- mediapipe
MIN_DETECTION_CONFIDENCE = 0.5
MIN_TRACKING_CONFIDENCE = 0.5
BLINK_THRESHOLD = 0.12              # eyelid gap / eye width below this = blink
BLINK_HYSTERESIS = 1.18             # openness must recover above threshold * factor
POST_BLINK_SETTLE_FRAMES = 2        # skip frames right after blink while lid opens

# ----------------------------------------------------------- calibration
CALIBRATION_GRID = 3                # 3 x 3 = 9 calibration points
CALIBRATION_MARGIN = 0.08           # fraction of screen kept free at the edges
CALIBRATION_SETTLE_SECONDS = 1.0    # time for the eyes to reach the dot
CALIBRATION_COLLECT_SECONDS = 1.5   # time during which samples are recorded
CALIBRATION_MIN_SAMPLES = 10        # restart a point if fewer valid frames
CALIBRATION_FILE = "calibration.json"

# ---------------------------------------------------------- gaze mapping
SMOOTHING_ALPHA = 0.25              # legacy EMA fallback (unused by One-Euro)
EYE_MEDIAN_WINDOW = 5               # rolling median frames in eye space
EYE_MAX_Z_JUMP = 3.5                # max single-frame jump in calibrated std units
ONE_EURO_MIN_CUTOFF = 0.5           # Hz: lower = steadier cursor on word
ONE_EURO_BETA = 0.004               # lower = gentler acceleration on gaze shifts
ONE_EURO_D_CUTOFF = 1.0             # Hz: derivative smoothing cutoff
FIXATION_RADIUS_PX = 18.0           # deadzone radius around fixation anchor (px)
SCREEN_JUMP_PX = 220.0              # jumps larger than this require confirmation
JUMP_CONFIRM_FRAMES = 3             # consecutive frames needed for large jumps
MAX_CURSOR_SPEED_PX_PER_SEC = 650.0 # cap max cursor glide speed (px/s)
HEAD_REG_LAMBDA = 0.05              # regularization for optional head-pose terms

# -------------------------------------------------------------- selection
DWELL_TIME = 1.20                   # seconds of steady gaze to select
GRACE_TIME = 0.35                   # tolerated gaze loss / blink (seconds)
COOLDOWN_TIME = 0.8                 # minimum gap between two selections
TILE_EXIT_MARGIN_PX = 22.0          # px outside active tile before immediate exit
TILE_SWITCH_CONFIRM_FRAMES = 3      # consecutive frames on new tile to switch

# ---------------------------------------------------------------- speech
SPEECH_RATE = 150
SPEECH_VOLUME = 1.0
SPEAK_WORD_ON_SELECT = True         # speak each word as it is chosen

# ------------------------------------------------------------------- GUI
FULLSCREEN = False
SHOW_GAZE_CURSOR = True             # small red dot showing estimated gaze
WINDOW_TITLE = "akshiTales"
WORD_GRID = [
    ["I", "You", "Want"],
    ["Need", "Water", "Food"],
    ["Help", "Yes", "No"],
]
ACTION_BUTTONS = ["Speak", "Delete", "Clear"]

COLOR_BG = "#fafafa"
COLOR_TILE = "#f2f2f2"
COLOR_ACTION = "#fdfdfd"
COLOR_HOVER = "#e6f5ea"
COLOR_PROGRESS = "#8fd3a3"
COLOR_SELECTED = "#b7e4c7"
COLOR_BORDER = "#e0e0e0"
COLOR_TEXT = "#111111"

FONT_FAMILY = "Helvetica"
FONT_TILE = (FONT_FAMILY, 30, "bold")
FONT_ACTION = (FONT_FAMILY, 22, "bold")
FONT_SENTENCE = (FONT_FAMILY, 34, "bold")
FONT_LABEL = (FONT_FAMILY, 16, "bold")
