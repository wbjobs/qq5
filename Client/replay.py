import pygame
import json
import sys
import os

SCREEN_WIDTH = 960
SCREEN_HEIGHT = 540
GROUND_Y = 460
FPS = 60
MAX_HEALTH = 100

PUNCH_RANGE = 60
KICK_RANGE = 80
SPECIAL_RANGE = 120


class ReplayCharacter:
    def __init__(self, color):
        self.x = 0
        self.y = 0
        self.width = 50
        self.height = 90
        self.facing_right = True
        self.color = color
        self.health = MAX_HEALTH
        self.is_punching = False
        self.is_kicking = False
        self.is_special = False

    def draw(self, surface):
        rect = pygame.Rect(self.x, self.y, self.width, self.height)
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
            return

        if self.facing_right:
            ax = self.x + self.width
        else:
            ax = self.x - length
        ay = self.y + self.height // 2 - 10
        pygame.draw.rect(surface, color, (ax, ay, length, 20), 3)


class ReplayPlayer:
    def __init__(self, replay_path):
        self.replay_data = self._load_replay(replay_path)
        self.current_frame = 0
        self.total_frames = len(self.replay_data.get('frames', []))
        self.header = self.replay_data.get('header', {})
        self.paused = False
        self.speed = 1.0
        self._frame_accumulator = 0.0

        self.player1 = ReplayCharacter((255, 100, 100))
        self.player2 = ReplayCharacter((100, 100, 255))

        if self.total_frames > 0:
            self._apply_frame(0)

    def _load_replay(self, path):
        with open(path, 'r') as f:
            return json.load(f)

    def _apply_frame(self, idx):
        if idx < 0 or idx >= self.total_frames:
            return

        frame = self.replay_data['frames'][idx]

        self.player1.x = frame.get('p1_x', 200)
        self.player1.y = frame.get('p1_y', GROUND_Y - 90)
        self.player1.facing_right = frame.get('p1_facing_right', True)
        self.player1.health = frame.get('p1_health', MAX_HEALTH)
        self.player1.is_punching = frame.get('p1_punching', False)
        self.player1.is_kicking = frame.get('p1_kicking', False)
        self.player1.is_special = frame.get('p1_special_attacking', False)

        self.player2.x = frame.get('p2_x', 760)
        self.player2.y = frame.get('p2_y', GROUND_Y - 90)
        self.player2.facing_right = frame.get('p2_facing_right', False)
        self.player2.health = frame.get('p2_health', MAX_HEALTH)
        self.player2.is_punching = frame.get('p2_punching', False)
        self.player2.is_kicking = frame.get('p2_kicking', False)
        self.player2.is_special = frame.get('p2_special_attacking', False)

    def advance(self):
        if self.paused:
            return

        self._frame_accumulator += self.speed
        while self._frame_accumulator >= 1.0 and self.current_frame < self.total_frames - 1:
            self._frame_accumulator -= 1.0
            self.current_frame += 1
            self._apply_frame(self.current_frame)

    def seek(self, frame_idx):
        self.current_frame = max(0, min(frame_idx, self.total_frames - 1))
        self._frame_accumulator = 0.0
        self._apply_frame(self.current_frame)

    def seek_ratio(self, ratio):
        target = int(ratio * (self.total_frames - 1))
        self.seek(target)

    def toggle_pause(self):
        self.paused = not self.paused

    def set_speed(self, speed):
        self.speed = max(0.25, min(speed, 4.0))

    def step_forward(self, frames=1):
        self.seek(self.current_frame + frames)

    def step_backward(self, frames=1):
        self.seek(self.current_frame - frames)

    @property
    def game_over(self):
        if self.current_frame >= self.total_frames:
            return False
        return self.replay_data['frames'][self.current_frame].get('game_over', False)

    @property
    def winner(self):
        if self.current_frame >= self.total_frames:
            return 0
        return self.replay_data['frames'][self.current_frame].get('winner', 0)

    def draw(self, surface):
        surface.fill((40, 40, 60))
        pygame.draw.rect(surface, (80, 80, 100), (0, GROUND_Y, SCREEN_WIDTH, SCREEN_HEIGHT - GROUND_Y))

        self.player1.draw(surface)
        self.player2.draw(surface)

        self._draw_health_bar(surface, 20, 20, self.player1.health, (255, 100, 100), "P1")
        self._draw_health_bar(surface, SCREEN_WIDTH - 220, 20, self.player2.health, (100, 100, 255), "P2")

        self._draw_timeline(surface)

        font = pygame.font.Font(None, 36)
        frame_text = font.render(f"Frame: {self.current_frame}/{self.total_frames - 1}", True, (255, 255, 255))
        surface.blit(frame_text, (SCREEN_WIDTH // 2 - 80, 15))

        if self.paused:
            pause_text = font.render("PAUSED", True, (255, 255, 0))
            surface.blit(pause_text, (SCREEN_WIDTH // 2 - 40, SCREEN_HEIGHT // 2 - 60))

        font_sm = pygame.font.Font(None, 24)
        speed_text = font_sm.render(f"Speed: {self.speed:.2f}x", True, (200, 200, 200))
        surface.blit(speed_text, (20, SCREEN_HEIGHT - 25))

        if self.game_over:
            font_big = pygame.font.Font(None, 72)
            text = font_big.render(f"Player {self.winner} Wins!", True, (255, 215, 0))
            rect = text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2))
            surface.blit(text, rect)

        controls = font_sm.render("Space:Pause  ←→:Step  ↑↓:Speed  Click:Seek", True, (150, 150, 150))
        surface.blit(controls, (SCREEN_WIDTH // 2 - 180, SCREEN_HEIGHT - 25))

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

    def _draw_timeline(self, surface):
        bar_x = 40
        bar_y = SCREEN_HEIGHT - 50
        bar_w = SCREEN_WIDTH - 80
        bar_h = 10

        pygame.draw.rect(surface, (60, 60, 80), (bar_x, bar_y, bar_w, bar_h))

        if self.total_frames > 0:
            progress = self.current_frame / max(1, self.total_frames - 1)
            fill_w = int(bar_w * progress)
            pygame.draw.rect(surface, (100, 200, 100), (bar_x, bar_y, fill_w, bar_h))

            handle_x = bar_x + fill_w
            pygame.draw.rect(surface, (255, 255, 255), (handle_x - 3, bar_y - 2, 6, bar_h + 4))

        pygame.draw.rect(surface, (150, 150, 150), (bar_x, bar_y, bar_w, bar_h), 1)

    def get_timeline_rect(self):
        return pygame.Rect(40, SCREEN_HEIGHT - 55, SCREEN_WIDTH - 80, 20)


def main():
    if len(sys.argv) < 2:
        print("Usage: python replay.py <replay_file.json>")
        print("  Controls:")
        print("    Space      - Pause/Resume")
        print("    Left/Right - Step frame backward/forward")
        print("    Up/Down    - Increase/decrease playback speed")
        print("    Click      - Seek to position on timeline")
        print("    R          - Restart from beginning")
        print("    Q/Esc      - Quit")
        sys.exit(1)

    replay_path = sys.argv[1]
    if not os.path.exists(replay_path):
        print(f"Replay file not found: {replay_path}")
        sys.exit(1)

    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption(f"Fighter Replay - {os.path.basename(replay_path)}")
    clock = pygame.time.Clock()

    player = ReplayPlayer(replay_path)
    print(f"Loaded replay: {player.total_frames} frames ({player.total_frames / 60:.1f}s)")

    running = True
    dragging_timeline = False

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_q, pygame.K_ESCAPE):
                    running = False
                elif event.key == pygame.K_SPACE:
                    player.toggle_pause()
                elif event.key == pygame.K_RIGHT:
                    player.step_forward(5)
                elif event.key == pygame.K_LEFT:
                    player.step_backward(5)
                elif event.key == pygame.K_UP:
                    player.set_speed(player.speed + 0.25)
                    print(f"Speed: {player.speed:.2f}x")
                elif event.key == pygame.K_DOWN:
                    player.set_speed(player.speed - 0.25)
                    print(f"Speed: {player.speed:.2f}x")
                elif event.key == pygame.K_r:
                    player.seek(0)
                    player.paused = False

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    timeline_rect = player.get_timeline_rect()
                    if timeline_rect.collidepoint(event.pos):
                        dragging_timeline = True
                        ratio = (event.pos[0] - timeline_rect.x) / timeline_rect.width
                        player.seek_ratio(ratio)

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    dragging_timeline = False

            elif event.type == pygame.MOUSEMOTION:
                if dragging_timeline:
                    timeline_rect = player.get_timeline_rect()
                    ratio = (event.pos[0] - timeline_rect.x) / timeline_rect.width
                    ratio = max(0, min(1, ratio))
                    player.seek_ratio(ratio)

        player.advance()
        player.draw(screen)
        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()


if __name__ == '__main__':
    main()
