import cv2
import mediapipe as mp
import numpy as np
import threading
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from pynput.mouse import Button, Controller
import os
import ctypes
import keyinput
import math

mouse = Controller()
screen_width = ctypes.windll.user32.GetSystemMetrics(0)
screen_height = ctypes.windll.user32.GetSystemMetrics(1)
mpHands = mp.solutions.hands
hands = mpHands.Hands(
    static_image_mode=False,
    model_complexity=1,
    min_detection_confidence=0.95,
    min_tracking_confidence=0.95,
    max_num_hands=2
)

smoothed_x, smoothed_y = None, None
is_dragging = False

def is_thumb_closed(landmarks):
    return landmarks[4][0] < landmarks[3][0]

def are_all_fingers_open(landmarks):
    return all(landmarks[i][1] < landmarks[i - 2][1] for i in [8, 12, 16, 20])

def are_ring_pinky_closed(landmarks):
    return landmarks[16][1] > landmarks[14][1] and landmarks[20][1] > landmarks[18][1]

def is_index_finger_bent(landmarks):
    return landmarks[8][1] > landmarks[6][1]

def is_middle_finger_bent(landmarks):
    return landmarks[12][1] > landmarks[10][1]

def are_index_middle_ring_extended(landmarks):
    return landmarks[8][1] < landmarks[6][1] and landmarks[12][1] < landmarks[10][1] and landmarks[16][1] < landmarks[14][1]

def is_scroll_gesture(landmarks):
    return landmarks[8][1] < landmarks[6][1] and landmarks[12][1] < landmarks[10][1] and landmarks[16][1] < landmarks[14][1]

def is_hold_drag_gesture(landmarks):
    return (is_thumb_closed(landmarks) and 
            landmarks[8][1] < landmarks[6][1] and  
            landmarks[12][1] < landmarks[10][1] and  
            landmarks[16][1] < landmarks[14][1] and  
            landmarks[20][1] < landmarks[18][1]) 

def are_all_fingers_closed(landmarks):
    return all(landmarks[i][1] > landmarks[i - 2][1] for i in [8, 12, 16, 20])

def move_mouse(x, y):
    global smoothed_x, smoothed_y
    ema_alpha = 0.3  # Adjust EMA factor (higher = more responsive, lower = smoother)
    movement_threshold = 5  # Lower threshold for better responsiveness

    if x is not None and y is not None:
        # Normalize x and y values to ensure even movement across all directions
        x = (x - 0.5) * 2  # Converts range from [0,1] to [-1,1] (centered movement)
        y = (y - 0.5) * 2

        # Scale movement to the full screen with slight boost
        x = np.clip((x * screen_width * 1.1) + (screen_width / 2), 0, screen_width)
        y = np.clip((y * screen_height * 1.1) + (screen_height / 2), 0, screen_height)

        if smoothed_x is None or smoothed_y is None:
            smoothed_x, smoothed_y = x, y  

        # Apply Exponential Moving Average (EMA) for smoother cursor movement
        smoothed_x = (ema_alpha * x) + ((1 - ema_alpha) * smoothed_x)
        smoothed_y = (ema_alpha * y) + ((1 - ema_alpha) * smoothed_y)

        # Improve sensitivity for smoother cursor movement
        if abs(smoothed_x - x) < movement_threshold and abs(smoothed_y - y) < movement_threshold:
            return  

        # Move the cursor smoothly
        ctypes.windll.user32.SetCursorPos(int(smoothed_x), int(smoothed_y))



def scroll(vertical):
    delta = 120 if vertical == "up" else -120
    ctypes.windll.user32.mouse_event(0x0800, 0, 0, delta, 0)

def open_keyboard():
    os.system("start osk")

def execute_action(action):
    actions = {
        "left_click": lambda: [
            ctypes.windll.user32.mouse_event(2, 0, 0, 0, 0),
            ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0)
        ],
        "right_click": lambda: [
            ctypes.windll.user32.mouse_event(8, 0, 0, 0, 0),
            ctypes.windll.user32.mouse_event(16, 0, 0, 0, 0)
        ],
        "double_click": lambda: [
            ctypes.windll.user32.mouse_event(2, 0, 0, 0, 0),
            ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0),
            ctypes.windll.user32.mouse_event(2, 0, 0, 0, 0),
            ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0)
        ],
        "open_keyboard": open_keyboard,
        "scroll_up": lambda: scroll("up"),
        "scroll_down": lambda: scroll("down")
    }
    if action in actions:
        actions[action]()

last_click_action = None 
last_left_click = False
last_right_click = False
last_double_click = False

def detect_gesture(frame, landmarks_list):
    global is_dragging, last_left_click, last_right_click, last_double_click

    if not landmarks_list:  # Ensure the list is not empty
        return  # No hands detected, return early

    # If two hands are detected, check if both have open fingers to open OSK
    if len(landmarks_list) == 2:
        if are_all_fingers_open(landmarks_list[0]) and are_all_fingers_open(landmarks_list[1]):
            execute_action("open_keyboard")
            return  # Stop further processing when OSK is opened

    # Only process gestures for a single hand
    landmarks = landmarks_list[0]  # Now safe to access
    if not landmarks:  # Ensure landmarks exist
        return

    index_tip_x, index_tip_y = landmarks[8][0], landmarks[8][1]

    # Move mouse if thumb is closed
    if is_thumb_closed(landmarks):
        move_mouse(index_tip_x, index_tip_y)

    # Dragging should only work when one hand is detected
    if is_hold_drag_gesture(landmarks):
        if not is_dragging:
            is_dragging = True
            ctypes.windll.user32.mouse_event(2, 0, 0, 0, 0)
    else:
        if is_dragging:
            is_dragging = False
            ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0)

    # Clicking gestures (executed once per gesture)
    if are_ring_pinky_closed(landmarks):
        if is_index_finger_bent(landmarks) and not is_middle_finger_bent(landmarks):
            if not last_left_click:  # Prevent multiple clicks
                execute_action("left_click")
                last_left_click = True
        else:
            last_left_click = False  # Reset when the gesture is released

        if is_middle_finger_bent(landmarks) and not is_index_finger_bent(landmarks):
            if not last_right_click:  # Prevent multiple clicks
                execute_action("right_click")
                last_right_click = True
        else:
            last_right_click = False  # Reset when the gesture is released

        if is_index_finger_bent(landmarks) and is_middle_finger_bent(landmarks):
            if not last_double_click:  # Prevent multiple clicks
                execute_action("double_click")
                last_double_click = True
        else:
            last_double_click = False  # Reset when the gesture is released

    # Scrolling gestures
    if is_scroll_gesture(landmarks):
        execute_action("scroll_up" if not is_thumb_closed(landmarks) else "scroll_down")


def handle_mouse_control():
    draw = mp.solutions.drawing_utils
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, screen_width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, screen_height)
    
    try:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            frame = cv2.flip(frame, 1)
            processed = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            
            landmarks_list = []
            if processed.multi_hand_landmarks:
                for hand_landmarks in processed.multi_hand_landmarks:
                    landmarks = [(lm.x, lm.y) for lm in hand_landmarks.landmark]
                    landmarks_list.append(landmarks)
                    draw.draw_landmarks(frame, hand_landmarks, mpHands.HAND_CONNECTIONS)
            
            detect_gesture(frame, landmarks_list)
            
            cv2.imshow('Hand Gesture Control - Mouse Mode', frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

def handle_racing_game():
    cap = cv2.VideoCapture(0)
    with mpHands.Hands(min_detection_confidence=0.5, min_tracking_confidence=0.5) as hands:
        while cap.isOpened():
            success, image = cap.read()
            if not success:
                continue

            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            results = hands.process(image)
            image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

            h, w, _ = image.shape
            hand_positions = []
            back_of_hand_detected = False

            if results.multi_hand_landmarks:
                for hand_landmarks in results.multi_hand_landmarks:
                    wrist = hand_landmarks.landmark[mpHands.HandLandmark.WRIST]
                    index_finger_tip = hand_landmarks.landmark[mpHands.HandLandmark.INDEX_FINGER_TIP]
                    thumb_tip = hand_landmarks.landmark[mpHands.HandLandmark.THUMB_TIP]

                    if wrist.y < index_finger_tip.y and wrist.y < thumb_tip.y:
                        back_of_hand_detected = True
                   
                    hand_positions.append((int(wrist.x * w), int(wrist.y * h)))

            if back_of_hand_detected:
                keyinput.press_key('s')
                keyinput.release_key('w')
                keyinput.release_key('a')
                keyinput.release_key('d')
            elif len(hand_positions) == 2:
                x1, y1 = hand_positions[0]
                x2, y2 = hand_positions[1]
                angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
                if angle < -10:
                    keyinput.press_key('d')
                    keyinput.release_key('a')
                    keyinput.release_key('s')
                elif angle > 10:
                    keyinput.press_key('a')
                    keyinput.release_key('d')
                    keyinput.release_key('s')
                else:
                    keyinput.press_key('w')
                    keyinput.release_key('a')
                    keyinput.release_key('d')
                    keyinput.release_key('s')

            cv2.imshow("Steering Control", cv2.flip(image, 1))
            if cv2.waitKey(5) & 0xFF == ord('q'):
                break
    cap.release()
    cv2.destroyAllWindows()

def start_application():
    root = tk.Tk()
    root.title("Gesture Control Application")
    root.geometry("800x600")
    root.configure(bg="#121212")
    
    bg_image = Image.open("image.jpg")
    bg_image = bg_image.resize((800, 600), Image.Resampling.LANCZOS)
    bg_photo = ImageTk.PhotoImage(bg_image)
    
    bg_label = tk.Label(root, image=bg_photo)
    bg_label.place(x=0, y=0, relwidth=1, relheight=1)
    
    ttk.Button(root, text="Mouse Control", command=lambda: threading.Thread(target=handle_mouse_control).start()).pack(pady=10)
    ttk.Button(root, text="Racing Game Control", command=lambda: threading.Thread(target=handle_racing_game, daemon=True).start()).pack(pady=10)

    root.mainloop()

if __name__ == '__main__':
    start_application()