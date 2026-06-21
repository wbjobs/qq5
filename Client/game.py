import pygame
import socket
import json
import time
import copy
from collections import deque
from input import InputState, InputManager, InputButton
from behavior_tree import FightAI

SCREEN_WIDTH = 960
SCREEN_HEIGHT = 540
GROUND_Y = 460
FPS = 60
GRAVITY = 0.8
JUMP_FORCE = -15
MOVE_SPEED = 5
MAX_HEALTH = 100

PUNCH_DAMAGE = 8
PUNCH_RANGE = 60
PUNCH_COOLDOWN = 15

KICK_DAMAGE = 12
KICK_RANGE = 80
KICK_COOLDOWN = 25

SPECIAL_DAMAGE = 25
SPECIAL_RANGE = 120
SPECIAL_COOLDOWN = 60

MAX_PREDICTION_FRAMES = 10


class Character:
    def __init__(self, x, y, facing_right=True, color=(255, 100, 100)):
        self.x = x
        self.y = y
        self.vx = 0
        self.vy = 0
        self.width = 50
        self.height = 90
        self.facing_right = facing_right
        self.color = color
        self.health = MAX_HEALTH
        self.is_grounded = True
        self.punch_cooldown = 0
        self.kick_cooldown = 0
        self.special_cooldown = 0
        self.is_punching = False
        self.is_kicking = False
        self.is_special = False
        self.attack_timer = 0
        self.hit_stun = 0
        self.anim_frame = 0

    def apply_input(self, input_state, is_local=False):
        if self.hit_stun > 0:
            self.hit_stun -= 1
            if self.hit_stun <= 0:
                self.vx = 0
            return

        if self.attack_timer > 0:
            self.attack_timer -= 1
            if self.attack_timer <= 0:
                self.is_punching = False
                self.is_kicking = False
                self.is_special = False

        if self.punch_cooldown > 0:
            self.punch_cooldown -= 1
        if self.kick_cooldown > 0:
            self.kick_cooldown -= 1
        if self.special_cooldown > 0:
            self.special_cooldown -= 1

        left = input_state.buttons[InputButton.LEFT]
        right = input_state.buttons[InputButton.RIGHT]
        up = input_state.buttons[InputButton.UP]
        punch = input_state.buttons[InputButton.PUNCH]
        kick = input_state.buttons[InputButton.KICK]

        if not self.is_attacking():
            if left and not right:
                self.vx = -MOVE_SPEED
                self.facing_right = False
            elif right and not left:
                self.vx = MOVE_SPEED
                self.facing_right = True
            else:
                self.vx = 0

        if up and self.is_grounded and not self.is_attacking():
            self.vy = JUMP_FORCE
            self.is_grounded = False

        if punch and self.punch_cooldown <= 0 and not self.is_attacking():
            self.is_punching = True
            self.attack_timer = 10
            self.punch_cooldown = PUNCH_COOLDOWN
            self.vx = 0

        if kick and self.kick_cooldown <= 0 and not self.is_attacking():
            self.is_kicking = True
            self.attack_timer = 15
            self.kick_cooldown = KICK_COOLDOWN
            self.vx = 0

    def trigger_special(self):
        if self.special_cooldown <= 0 and not self.is_attacking():
            self.is_special = True
            self.attack_timer = 25
            self.special_cooldown = SPECIAL_COOLDOWN
            self.vx = 0
            return True
        return False

    def is_attacking(self):
        return self.is_punching or self.is_kicking or self.is_special

    def get_attack_hitbox(self):
        if not self.is_attacking():
            return None

        if self.is_punching:
            w = PUNCH_RANGE
            dmg = PUNCH_DAMAGE
        elif self.is_kicking:
            w = KICK_RANGE
            dmg = KICK_DAMAGE
        elif self.is_special:
            w = SPECIAL_RANGE
            dmg = SPECIAL_DAMAGE
        else:
            return None

        h = 40
        if self.facing_right:
            x = self.x + self.width // 2
        else:
            x = self.x - self.width // 2 - w
        y = self.y + self.height // 2 - h // 2

        return {'x': x, 'y': y, 'w': w, 'h': h, 'damage': dmg}

    def take_damage(self, damage, attacker_facing_right):
        self.health -= damage
        self.hit_stun = 20
        self.is_punching = False
        self.is_kicking = False
        self.is_special = False
        self.attack_timer = 0
        if attacker_facing_right:
            self.vx = 8
        else:
            self.vx = -8
        self.vy = -3
        self.is_grounded = False

    def update_physics(self):
        self.vy += GRAVITY
        self.x += self.vx
        self.y += self.vy

        if self.y + self.height >= GROUND_Y:
            self.y = GROUND_Y - self.height
            self.vy = 0
            self.is_grounded = True

        if self.x < 0:
            self.x = 0
        if self.x + self.width > SCREEN_WIDTH:
            self.x = SCREEN_WIDTH - self.width

        self.anim_frame = (self.anim_frame + 1) % 60

    def get_rect(self):
        return pygame.Rect(self.x, self.y, self.width, self.height)

    def draw(self, surface):
        rect = self.get_rect()
        pygame.draw.rect(surface, self.color, rect)

        eye_size = 6
        eye_y = self.y + 20
        if self.facing_right:
            eye_x = self.x + self.width - 18
        else:
            eye_x = self.x + 12
        pygame.draw.rect(surface, (255, 255, 255), (eye_x, eye_y, eye_size, eye_size))

        if self.is_punching:
            color = (255, 255, 0)
            length = PUNCH_RANGE
        elif self.is_kicking:
            color = (0, 255, 255)
            length = KICK_RANGE
        elif self.is_special:
            color = (255, 0, 255)
            length = SPECIAL_RANGE
        else:
            color = None
            length = 0

        if color:
            if self.facing_right:
                ax = self.x + self.width
                aw = length
            else:
                ax = self.x - length
                aw = length
            ay = self.y + self.height // 2 - 10
            ah = 20
            pygame.draw.rect(surface, color, (ax, ay, aw, ah), 3)

        if self.hit_stun > 0:
            flash = pygame.Surface((self.width, self.height))
            flash.set_alpha(128)
            flash.fill((255, 255, 255))
            surface.blit(flash, (self.x, self.y))


def rects_overlap(a, b):
    return (a['x'] < b['x'] + b['w'] and
            a['x'] + a['w'] > b['x'] and
            a['y'] < b['y'] + b['h'] and
            a['y'] + a['h'] > b['y'])


class GameState:
    def __init__(self):
        self.frame = 0
        self.player1 = Character(200, GROUND_Y - 90, facing_right=True, color=(255, 100, 100))
        self.player2 = Character(760, GROUND_Y - 90, facing_right=False, color=(100, 100, 255))
        self.game_over = False
        self.winner = 0
        self.special_triggered_p1 = False
        self.special_triggered_p2 = False

    def save_snapshot(self):
        return {
            'frame': self.frame,
            'p1': copy.deepcopy(self.player1),
            'p2': copy.deepcopy(self.player2),
            'game_over': self.game_over,
            'winner': self.winner,
        }

    def restore_snapshot(self, snap):
        self.frame = snap['frame']
        self.player1 = copy.deepcopy(snap['p1'])
        self.player2 = copy.deepcopy(snap['p2'])
        self.game_over = snap['game_over']
        self.winner = snap['winner']

    def step(self, input_p1, input_p2, special_p1=False, special_p2=False):
        self.frame += 1

        self.player1.apply_input(input_p1)
        self.player2.apply_input(input_p2)

        if special_p1:
            self.player1.trigger_special()
        if special_p2:
            self.player2.trigger_special()

        self.player1.update_physics()
        self.player2.update_physics()

        self._handle_attacks()
        self._handle_body_collision()

        if self.player1.health <= 0 and not self.game_over:
            self.game_over = True
            self.winner = 2
        if self.player2.health <= 0 and not self.game_over:
            self.game_over = True
            self.winner = 1

    def _handle_attacks(self):
        hitbox1 = self.player1.get_attack_hitbox()
        hitbox2 = self.player2.get_attack_hitbox()

        p2_rect = {
            'x': self.player2.x,
            'y': self.player2.y,
            'w': self.player2.width,
            'h': self.player2.height
        }
        p1_rect = {
            'x': self.player1.x,
            'y': self.player1.y,
            'w': self.player1.width,
            'h': self.player1.height
        }

        if hitbox1 and self.player2.hit_stun <= 0 and rects_overlap(hitbox1, p2_rect):
            self.player2.take_damage(hitbox1['damage'], self.player1.facing_right)

        if hitbox2 and self.player1.hit_stun <= 0 and rects_overlap(hitbox2, p1_rect):
            self.player1.take_damage(hitbox2['damage'], self.player2.facing_right)

    def _handle_body_collision(self):
        r1 = self.player1.get_rect()
        r2 = self.player2.get_rect()

        if r1.colliderect(r2):
            if self.player1.x < self.player2.x:
                overlap = r1.right - r2.left
                self.player1.x -= overlap // 2
                self.player2.x += overlap // 2
            else:
                overlap = r2.right - r1.left
                self.player2.x -= overlap // 2
                self.player1.x += overlap // 2

            if self.player1.x < 0:
                self.player1.x = 0
            if self.player1.x + self.player1.width > SCREEN_WIDTH:
                self.player1.x = SCREEN_WIDTH - self.player1.width
            if self.player2.x < 0:
                self.player2.x = 0
            if self.player2.x + self.player2.width > SCREEN_WIDTH:
                self.player2.x = SCREEN_WIDTH - self.player2.width

    def draw(self, surface):
        surface.fill((40, 40, 60))
        pygame.draw.rect(surface, (80, 80, 100), (0, GROUND_Y, SCREEN_WIDTH, SCREEN_HEIGHT - GROUND_Y))

        self.player1.draw(surface)
        self.player2.draw(surface)

        self._draw_health_bar(surface, 20, 20, self.player1.health, (255, 100, 100), "P1")
        self._draw_health_bar(surface, SCREEN_WIDTH - 220, 20, self.player2.health, (100, 100, 255), "P2")

        font = pygame.font.Font(None, 36)
        frame_text = font.render(f"Frame: {self.frame}", True, (255, 255, 255))
        surface.blit(frame_text, (SCREEN_WIDTH // 2 - 50, 15))

        if self.game_over:
            font_big = pygame.font.Font(None, 72)
            text = font_big.render(f"Player {self.winner} Wins!", True, (255, 215, 0))
            rect = text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2))
            surface.blit(text, rect)

    def _draw_health_bar(self, surface, x, y, health, color, label):
        width = 200
        height = 25
        pygame.draw.rect(surface, (100, 100, 100), (x, y, width, height))
        fill_width = max(0, int(width * (health / MAX_HEALTH)))
        pygame.draw.rect(surface, color, (x, y, fill_width, height))
        pygame.draw.rect(surface, (255, 255, 255), (x, y, width, height), 2)

        font = pygame.font.Font(None, 24)
        text = font.render(label, True, (255, 255, 255))
        surface.blit(text, (x + 5, y + 3))


class NetworkClient:
    def __init__(self, host='127.0.0.1', port=8888):
        self.host = host
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(0.01)
        self.player_id = 0
        self.connected = False
        self.confirmed_frame = -1
        self._unacked_inputs = {}

    def connect(self):
        try:
            msg = json.dumps({'type': 'join'}).encode()
            self.sock.sendto(msg, (self.host, self.port))
            self.sock.settimeout(5)
            data, _ = self.sock.recvfrom(4096)
            resp = json.loads(data.decode())
            if resp.get('type') == 'joined':
                self.player_id = resp['player_id']
                self.connected = True
                print(f"Connected as Player {self.player_id}")
            self.sock.settimeout(0.01)
            return self.connected
        except Exception as e:
            print(f"Connection failed: {e}")
            return False

    def send_input(self, frame, input_int, combo_attempt=None):
        msg = {
            'type': 'input',
            'player_id': self.player_id,
            'frame': frame,
            'input': input_int
        }
        if combo_attempt:
            msg['combo'] = combo_attempt
        data = json.dumps(msg).encode()
        self.sock.sendto(data, (self.host, self.port))
        self._unacked_inputs[frame] = (input_int, combo_attempt)

    def resend_unacked(self, confirmed_frame):
        for frame in list(self._unacked_inputs.keys()):
            if frame <= confirmed_frame:
                del self._unacked_inputs[frame]
            else:
                input_int, combo = self._unacked_inputs[frame]
                msg = {
                    'type': 'input',
                    'player_id': self.player_id,
                    'frame': frame,
                    'input': input_int
                }
                if combo:
                    msg['combo'] = combo
                data = json.dumps(msg).encode()
                self.sock.sendto(data, (self.host, self.port))

    def receive(self):
        frames = []
        try:
            while True:
                data, _ = self.sock.recvfrom(4096)
                msg = json.loads(data.decode())
                if msg.get('type') == 'frame':
                    frames.append(msg)
        except socket.timeout:
            pass
        except Exception as e:
            print(f"Receive error: {e}")
        return frames

    def close(self):
        self.sock.close()


class LockstepGame:
    def __init__(self, use_network=True, ai_opponent=False):
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("Fighter - Lockstep")
        self.clock = pygame.time.Clock()
        self.running = True
        self.game_state = GameState()
        self.use_network = use_network
        self.ai_opponent = ai_opponent

        self.local_input_mgr_p1 = InputManager(player_id=1)
        self.local_input_mgr_p2 = InputManager(player_id=2)

        self.ai = FightAI() if ai_opponent else None

        self.network = NetworkClient() if use_network else None
        self.network_connected = False
        self.local_player_id = 1

        self._confirmed_frame = -1
        self._predicted_frame = -1
        self._confirmed_snapshots = {}
        self._confirmed_inputs = {}
        self._local_input_cache = {}
        self._pending_server_frames = {}

        self._input_p1_buffer = deque(maxlen=120)
        self._input_p2_buffer = deque(maxlen=120)

        self._resend_timer = 0
        self._resend_interval = 3

    def start(self):
        if self.use_network:
            if not self.network.connect():
                print("Failed to connect. Running local 2-player mode.")
                self.use_network = False
            else:
                self.local_player_id = self.network.player_id
                self.network_connected = True

        self._run()

    def _run(self):
        while self.running:
            self._handle_events()

            if self.use_network:
                self._network_step()
            else:
                self._local_step()

            self._render()
            self.clock.tick(FPS)

        pygame.quit()
        if self.network:
            self.network.close()

    def _handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            self.local_input_mgr_p1.handle_event(event)
            if not self.use_network:
                self.local_input_mgr_p2.handle_event(event)

    def _local_step(self):
        input_p1 = self.local_input_mgr_p1.tick_frame()

        if self.ai_opponent and self.ai:
            input_p2 = self.ai.update(self.game_state.player2, self.game_state.player1)
            input_p2.frame = self.game_state.frame
        else:
            input_p2 = self.local_input_mgr_p2.tick_frame()

        self._input_p1_buffer.append(input_p1)
        self._input_p2_buffer.append(input_p2)

        if not self.game_state.game_over:
            self.game_state.step(input_p1, input_p2)

    def _network_step(self):
        self._collect_and_send_input()
        self._receive_server_frames()
        self._process_confirmed_frames()
        self._predict_ahead()
        self._handle_resend()

    def _collect_and_send_input(self):
        next_frame = self._predicted_frame + 1
        local_input = None
        if self.local_player_id == 1:
            local_input = self.local_input_mgr_p1.tick_frame()
        else:
            local_input = self.local_input_mgr_p2.tick_frame()

        self._local_input_cache[next_frame] = local_input

        combo_attempt = self._detect_local_combo()
        self.network.send_input(next_frame, local_input.to_int(), combo_attempt)

    def _receive_server_frames(self):
        frames = self.network.receive()
        for f in frames:
            frame_num = f['frame']
            self._pending_server_frames[frame_num] = f

    def _process_confirmed_frames(self):
        while self._confirmed_frame + 1 in self._pending_server_frames:
            target_frame = self._confirmed_frame + 1
            fdata = self._pending_server_frames.pop(target_frame)

            needs_rollback = self._check_prediction_mismatch(fdata)

            if needs_rollback and self._confirmed_frame in self._confirmed_snapshots:
                snap = self._confirmed_snapshots[self._confirmed_frame]
                self.game_state.restore_snapshot(snap)
                self._replay_from_confirmed(fdata)
            else:
                input_p1 = InputState.from_int(fdata['p1_input'], target_frame)
                input_p2 = InputState.from_int(fdata['p2_input'], target_frame)
                special_p1 = fdata.get('p1_special', False)
                special_p2 = fdata.get('p2_special', False)

                self._input_p1_buffer.append(input_p1)
                self._input_p2_buffer.append(input_p2)

                if not self.game_state.game_over:
                    self.game_state.step(input_p1, input_p2, special_p1, special_p2)

            self._confirmed_frame = target_frame
            self._confirmed_snapshots[target_frame] = self.game_state.save_snapshot()

            cutoff = target_frame - 60
            for f in list(self._confirmed_snapshots.keys()):
                if f < cutoff:
                    del self._confirmed_snapshots[f]
            for f in list(self._confirmed_inputs.keys()):
                if f < cutoff:
                    del self._confirmed_inputs[f]

            self._confirmed_inputs[target_frame] = fdata

    def _check_prediction_mismatch(self, fdata):
        frame_num = fdata['frame']
        if frame_num not in self._local_input_cache:
            return False

        if self.local_player_id == 1:
            server_input = fdata['p1_input']
        else:
            server_input = fdata['p2_input']

        cached = self._local_input_cache.get(frame_num)
        if cached is None:
            return False

        return cached.to_int() != server_input

    def _replay_from_confirmed(self, latest_fdata):
        target_frame = self._confirmed_frame + 1
        for f in range(target_frame, self._predicted_frame + 1):
            if f in self._pending_server_frames:
                fdata = self._pending_server_frames.pop(f)
                input_p1 = InputState.from_int(fdata['p1_input'], f)
                input_p2 = InputState.from_int(fdata['p2_input'], f)
                special_p1 = fdata.get('p1_special', False)
                special_p2 = fdata.get('p2_special', False)
            elif f in self._confirmed_inputs:
                prev = self._confirmed_inputs[f]
                input_p1 = InputState.from_int(prev['p1_input'], f)
                input_p2 = InputState.from_int(prev['p2_input'], f)
                special_p1 = prev.get('p1_special', False)
                special_p2 = prev.get('p2_special', False)
            else:
                if self.local_player_id == 1:
                    p1_input_int = self._local_input_cache.get(f, InputState()).to_int()
                    p2_input_int = 0
                else:
                    p1_input_int = 0
                    p2_input_int = self._local_input_cache.get(f, InputState()).to_int()
                input_p1 = InputState.from_int(p1_input_int, f)
                input_p2 = InputState.from_int(p2_input_int, f)
                special_p1 = False
                special_p2 = False

            self._input_p1_buffer.append(input_p1)
            self._input_p2_buffer.append(input_p2)

            if not self.game_state.game_over:
                self.game_state.step(input_p1, input_p2, special_p1, special_p2)

    def _predict_ahead(self):
        if self._predicted_frame <= self._confirmed_frame:
            self._predicted_frame = self._confirmed_frame

        gap = self._predicted_frame - self._confirmed_frame
        if gap >= MAX_PREDICTION_FRAMES:
            return

        if gap < MAX_PREDICTION_FRAMES:
            for _ in range(MAX_PREDICTION_FRAMES - gap):
                next_f = self._predicted_frame + 1
                local_cached = self._local_input_cache.get(next_f)
                if local_cached is None:
                    break

                if self.local_player_id == 1:
                    input_p1 = local_cached
                    input_p2 = InputState.from_int(0, next_f)
                else:
                    input_p1 = InputState.from_int(0, next_f)
                    input_p2 = local_cached

                if not self.game_state.game_over:
                    self.game_state.step(input_p1, input_p2)
                self._predicted_frame = next_f

    def _handle_resend(self):
        self._resend_timer += 1
        if self._resend_timer >= self._resend_interval:
            self._resend_timer = 0
            self.network.resend_unacked(self._confirmed_frame)

    def _detect_local_combo(self):
        history = []
        if self.local_player_id == 1:
            history = list(self._input_p1_buffer)[-30:]
        else:
            history = list(self._input_p2_buffer)[-30:]

        if len(history) < 10:
            return None

        sequence = []
        prev_buttons = [False] * 6
        for state in history:
            for i in range(6):
                if state.buttons[i] and not prev_buttons[i]:
                    sequence.append((state.frame, i))
            prev_buttons = state.buttons.copy()

        if len(sequence) >= 4:
            last4 = [s[1] for s in sequence[-4:]]
            if (last4[0] == InputButton.RIGHT and
                last4[1] == InputButton.DOWN and
                last4[2] in [InputButton.RIGHT, InputButton.DOWN] and
                last4[3] == InputButton.PUNCH):
                window = sequence[-1][0] - sequence[-4][0]
                if window <= 7:
                    return 'hadouken'

        return None

    def _render(self):
        self.game_state.draw(self.screen)

        if self.use_network:
            font = pygame.font.Font(None, 24)
            info = f"Confirmed: {self._confirmed_frame} | Predicted: {self._predicted_frame}"
            lag_text = font.render(info, True, (200, 200, 200))
            self.screen.blit(lag_text, (20, SCREEN_HEIGHT - 30))

            gap = self._predicted_frame - self._confirmed_frame
            if gap > 3:
                warn = font.render(f"Prediction gap: {gap}", True, (255, 100, 100))
                self.screen.blit(warn, (20, SCREEN_HEIGHT - 55))

        if self.ai_opponent and self.ai:
            font = pygame.font.Font(None, 24)
            bb = self.ai.blackboard
            dist_text = font.render(f"AI Dist: {bb.distance}", True, (180, 180, 255))
            self.screen.blit(dist_text, (SCREEN_WIDTH - 180, SCREEN_HEIGHT - 55))
            if bb.my_health < 30:
                mode = "DEFEND"
                color = (255, 100, 100)
            elif bb.distance < 90:
                mode = "ATTACK"
                color = (255, 255, 0)
            elif bb.distance >= 200:
                mode = "APPROACH"
                color = (100, 255, 100)
            else:
                mode = "MID"
                color = (200, 200, 200)
            mode_text = font.render(f"AI: {mode}", True, color)
            self.screen.blit(mode_text, (SCREEN_WIDTH - 180, SCREEN_HEIGHT - 30))

        pygame.display.flip()


if __name__ == '__main__':
    import sys
    use_net = '--local' not in sys.argv
    ai_mode = '--ai' in sys.argv
    game = LockstepGame(use_network=use_net, ai_opponent=ai_mode)
    game.start()
