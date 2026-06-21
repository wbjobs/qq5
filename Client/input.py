import pygame
from enum import IntEnum
from collections import deque


class InputButton(IntEnum):
    UP = 0
    DOWN = 1
    LEFT = 2
    RIGHT = 3
    PUNCH = 4
    KICK = 5


class InputState:
    def __init__(self):
        self.buttons = [False] * 6
        self.frame = 0

    def to_int(self):
        val = 0
        for i, pressed in enumerate(self.buttons):
            if pressed:
                val |= (1 << i)
        return val

    @staticmethod
    def from_int(val, frame=0):
        state = InputState()
        state.frame = frame
        for i in range(6):
            state.buttons[i] = bool(val & (1 << i))
        return state

    def __repr__(self):
        names = ['U', 'D', 'L', 'R', 'P', 'K']
        pressed = [names[i] for i, b in enumerate(self.buttons) if b]
        return f"Input(frame={self.frame}, {','.join(pressed) if pressed else 'none'})"


class InputRecorder:
    def __init__(self, history_size=60):
        self.history = deque(maxlen=history_size)
        self.current_state = InputState()

    def record(self, frame):
        state = InputState()
        state.buttons = self.current_state.buttons.copy()
        state.frame = frame
        self.history.append(state)
        return state

    def get_recent(self, count=30):
        return list(self.history)[-count:]


class InputManager:
    def __init__(self, player_id=1):
        self.player_id = player_id
        self.recorder = InputRecorder(history_size=120)
        self.frame_count = 0
        self._key_map = self._get_key_map()

    def _get_key_map(self):
        if self.player_id == 1:
            return {
                pygame.K_w: InputButton.UP,
                pygame.K_s: InputButton.DOWN,
                pygame.K_a: InputButton.LEFT,
                pygame.K_d: InputButton.RIGHT,
                pygame.K_j: InputButton.PUNCH,
                pygame.K_k: InputButton.KICK,
            }
        else:
            return {
                pygame.K_UP: InputButton.UP,
                pygame.K_DOWN: InputButton.DOWN,
                pygame.K_LEFT: InputButton.LEFT,
                pygame.K_RIGHT: InputButton.RIGHT,
                pygame.K_KP1: InputButton.PUNCH,
                pygame.K_KP2: InputButton.KICK,
            }

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key in self._key_map:
                btn = self._key_map[event.key]
                self.recorder.current_state.buttons[btn] = True
        elif event.type == pygame.KEYUP:
            if event.key in self._key_map:
                btn = self._key_map[event.key]
                self.recorder.current_state.buttons[btn] = False

    def tick_frame(self):
        state = self.recorder.record(self.frame_count)
        self.frame_count += 1
        return state

    def get_input_history(self, count=30):
        return self.recorder.get_recent(count)


def input_state_from_network(data_dict):
    return InputState.from_int(data_dict['input'], data_dict['frame'])
