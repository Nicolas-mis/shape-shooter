"""Shape Shooter - a small top-down arena shooter built with pygame.

Clear ten rounds. Each round a faster shape hunts you down: shoot it before it
touches you, and keep moving, because standing still for too long ends the run.
"""

import math
import random
from enum import Enum, auto

import pygame
from pygame.math import Vector2

# --- Settings (distances in pixels, times in seconds) -------------------------

WIDTH, HEIGHT = 800, 800
FPS = 60
MAX_FRAME_TIME = 1 / 30  # Caps movement per frame if the window stalls.

TOTAL_ROUNDS = 10
ROUND_DELAY = 0.8
CAMPING_LIMIT = 3.0
CAMPING_WARNING = 1.2
END_SCREEN_LOCK = 0.5  # Stops a held or mashed fire key skipping the end screen.

PLAYER_SIZE = 44
PLAYER_SPEED = 300
FIRE_COOLDOWN = 1 / 3

BULLET_RADIUS = 5
BULLET_SPEED = 600

ENEMY_RADIUS = 27
ENEMY_BASE_SPEED = 45
ENEMY_SPEED_STEP = 55
SAFE_SPAWN_DISTANCE = 250
SPAWN_POINTS = [
    Vector2(WIDTH * 0.5, HEIGHT * 0.15),
    Vector2(WIDTH * 0.85, HEIGHT * 0.5),
    Vector2(WIDTH * 0.5, HEIGHT * 0.85),
    Vector2(WIDTH * 0.15, HEIGHT * 0.5),
]

BACKGROUND = (18, 20, 32)
GRID = (28, 31, 48)
TEXT = (235, 238, 250)
MUTED = (140, 147, 175)
BLUE = (80, 160, 255)
YELLOW = (255, 214, 102)
RED = (255, 90, 95)
ENEMY_COLORS = [RED, (255, 150, 70), (225, 100, 220), (90, 215, 160)]


class State(Enum):
    MENU = auto()
    PLAYING = auto()
    PAUSED = auto()
    WON = auto()
    LOST = auto()


# --- Game objects -------------------------------------------------------------


class Player:
    def __init__(self):
        self.pos = Vector2(WIDTH / 2, HEIGHT / 2)
        self.cooldown = FIRE_COOLDOWN
        self.idle_time = 0.0

    @property
    def rect(self):
        rect = pygame.Rect(0, 0, PLAYER_SIZE, PLAYER_SIZE)
        rect.center = self.pos
        return rect

    def update(self, dt, direction):
        """Move in `direction`, stay in the arena and track time spent idle."""
        previous = self.pos.copy()
        if direction.length_squared() > 0:
            # Normalising keeps diagonal movement the same speed as straight.
            self.pos += direction.normalize() * PLAYER_SPEED * dt

        half = PLAYER_SIZE / 2
        self.pos.x = pygame.math.clamp(self.pos.x, half, WIDTH - half)
        self.pos.y = pygame.math.clamp(self.pos.y, half, HEIGHT - half)

        self.idle_time = self.idle_time + dt if self.pos == previous else 0.0
        self.cooldown = max(0.0, self.cooldown - dt)

    def shoot(self, target):
        """Return a bullet aimed at `target`, or None while reloading."""
        aim = target - self.pos
        if self.cooldown > 0 or aim.length_squared() == 0:
            return None
        self.cooldown = FIRE_COOLDOWN
        return Bullet(self.pos, aim.normalize())

    def draw(self, surface, target):
        aim = target - self.pos
        if aim.length_squared() > 0:
            barrel_end = self.pos + aim.normalize() * PLAYER_SIZE * 0.85
            pygame.draw.line(surface, TEXT, self.pos, barrel_end, 8)
        pygame.draw.rect(surface, BLUE, self.rect, border_radius=8)


class Bullet:
    def __init__(self, pos, direction):
        self.pos = Vector2(pos)
        self.velocity = direction * BULLET_SPEED

    def update(self, dt):
        self.pos += self.velocity * dt

    def on_screen(self):
        return 0 <= self.pos.x <= WIDTH and 0 <= self.pos.y <= HEIGHT

    def draw(self, surface):
        pygame.draw.circle(surface, YELLOW, self.pos, BULLET_RADIUS)


class Enemy:
    """A polygon that chases the player, getting faster every round."""

    def __init__(self, round_number, player_pos):
        self.pos = self.choose_spawn(player_pos)
        self.speed = ENEMY_BASE_SPEED + ENEMY_SPEED_STEP * (round_number - 1)
        variant = (round_number - 1) % len(ENEMY_COLORS)
        self.sides = 3 + variant
        self.color = ENEMY_COLORS[variant]
        self.angle = 0.0

    @staticmethod
    def choose_spawn(player_pos):
        """Pick a random spawn far from the player so no round starts unfairly."""
        safe = [p for p in SPAWN_POINTS
                if p.distance_to(player_pos) >= SAFE_SPAWN_DISTANCE]
        if safe:
            return Vector2(random.choice(safe))
        return Vector2(max(SPAWN_POINTS, key=player_pos.distance_to))

    def update(self, dt, player_pos):
        self.pos.move_towards_ip(player_pos, self.speed * dt)
        self.angle += 2 * dt

    def hits_player(self, player):
        """Circle-versus-rectangle test using the closest point on the player."""
        rect = player.rect
        closest = Vector2(pygame.math.clamp(self.pos.x, rect.left, rect.right),
                          pygame.math.clamp(self.pos.y, rect.top, rect.bottom))
        return self.pos.distance_to(closest) < ENEMY_RADIUS

    def hit_by(self, bullet):
        return self.pos.distance_to(bullet.pos) < ENEMY_RADIUS + BULLET_RADIUS

    def draw(self, surface):
        points = [
            self.pos + Vector2(ENEMY_RADIUS, 0).rotate_rad(
                self.angle + math.tau * i / self.sides)
            for i in range(self.sides)
        ]
        pygame.draw.polygon(surface, self.color, points)
        pygame.draw.aalines(surface, self.color, True, points)


class Particle:
    LIFETIME = 0.6

    def __init__(self, pos, color):
        self.pos = Vector2(pos)
        self.velocity = Vector2(random.uniform(60, 320), 0).rotate(
            random.uniform(0, 360))
        self.color = color
        self.life = self.LIFETIME

    def update(self, dt):
        self.pos += self.velocity * dt
        self.life -= dt

    def draw(self, surface):
        radius = max(1, round(6 * self.life / self.LIFETIME))
        pygame.draw.circle(surface, self.color, self.pos, radius)


# --- Game ---------------------------------------------------------------------


class Game:
    """Owns the game state. Rules live in update(), rendering in draw()."""

    def __init__(self, screen):
        self.screen = screen
        self.fonts = {size: pygame.font.Font(None, size) for size in (28, 36, 84)}
        self.overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.overlay.fill((*BACKGROUND, 215))
        self.running = True
        self.reset()
        self.set_state(State.MENU)

    def reset(self):
        """Start a fresh run."""
        self.player = Player()
        self.enemy = None
        self.bullets = []
        self.particles = []
        self.round = 1
        self.spawn_timer = ROUND_DELAY
        self.run_time = 0.0
        self.shots = 0
        self.hits = 0
        self.lose_reason = ""
        self.set_state(State.PLAYING)

    def set_state(self, state):
        self.state = state
        self.state_time = 0.0
        pygame.mouse.set_visible(state is not State.PLAYING)

    # Input

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.WINDOWFOCUSLOST:
            if self.state is State.PLAYING:
                self.set_state(State.PAUSED)
        elif event.type == pygame.KEYDOWN:
            self.handle_key(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.confirm()

    def handle_key(self, key):
        if key == pygame.K_ESCAPE:
            if self.state is State.PLAYING:
                self.set_state(State.PAUSED)
            else:
                self.running = False
        elif key == pygame.K_p:
            if self.state is State.PLAYING:
                self.set_state(State.PAUSED)
            elif self.state is State.PAUSED:
                self.set_state(State.PLAYING)
        elif key == pygame.K_r and self.state is not State.MENU:
            self.reset()
        elif key in (pygame.K_SPACE, pygame.K_RETURN):
            self.confirm()

    def confirm(self):
        """Handle the 'continue' action for whichever screen is showing."""
        if self.state is State.MENU:
            self.reset()
        elif self.state is State.PAUSED:
            self.set_state(State.PLAYING)
        elif self.state in (State.WON, State.LOST):
            if self.state_time >= END_SCREEN_LOCK:
                self.reset()

    @staticmethod
    def read_movement():
        keys = pygame.key.get_pressed()
        right = keys[pygame.K_d] or keys[pygame.K_RIGHT]
        left = keys[pygame.K_a] or keys[pygame.K_LEFT]
        down = keys[pygame.K_s] or keys[pygame.K_DOWN]
        up = keys[pygame.K_w] or keys[pygame.K_UP]
        return Vector2(right - left, down - up)

    @staticmethod
    def read_fire():
        return pygame.key.get_pressed()[pygame.K_SPACE] or pygame.mouse.get_pressed()[0]

    # Rules

    def update(self, dt, direction, firing, target):
        self.state_time += dt
        if self.state is State.PAUSED:
            return

        for particle in self.particles:
            particle.update(dt)
        self.particles = [p for p in self.particles if p.life > 0]

        if self.state is State.PLAYING:
            self.update_run(dt, direction, firing, target)

    def update_run(self, dt, direction, firing, target):
        self.run_time += dt
        self.player.update(dt, direction)

        if firing:
            bullet = self.player.shoot(target)
            if bullet:
                self.bullets.append(bullet)
                self.shots += 1

        for bullet in self.bullets:
            bullet.update(dt)
        self.bullets = [b for b in self.bullets if b.on_screen()]

        if self.enemy is None:
            self.spawn_timer -= dt
            if self.spawn_timer <= 0:
                self.enemy = Enemy(self.round, self.player.pos)
        else:
            self.enemy.update(dt, self.player.pos)
            self.check_collisions()

        if self.state is State.PLAYING and self.player.idle_time >= CAMPING_LIMIT:
            self.lose("No camping! Keep moving to stay alive.")

    def check_collisions(self):
        for bullet in self.bullets:
            if self.enemy.hit_by(bullet):
                self.bullets.remove(bullet)
                self.hits += 1
                self.clear_round()
                return
        if self.enemy.hits_player(self.player):
            self.lose("The shapes caught you.")

    def clear_round(self):
        self.explode(self.enemy.pos, self.enemy.color)
        self.enemy = None
        if self.round == TOTAL_ROUNDS:
            self.set_state(State.WON)
        else:
            self.round += 1
            self.spawn_timer = ROUND_DELAY

    def lose(self, reason):
        self.lose_reason = reason
        self.explode(self.player.pos, BLUE)
        self.set_state(State.LOST)

    def explode(self, pos, color):
        self.particles += [Particle(pos, color) for _ in range(28)]

    # Rendering

    def draw(self, target):
        self.screen.fill(BACKGROUND)
        for offset in range(0, WIDTH, 50):
            pygame.draw.line(self.screen, GRID, (offset, 0), (offset, HEIGHT))
            pygame.draw.line(self.screen, GRID, (0, offset), (WIDTH, offset))

        for bullet in self.bullets:
            bullet.draw(self.screen)
        if self.enemy:
            self.enemy.draw(self.screen)
        if self.state not in (State.MENU, State.LOST):
            self.player.draw(self.screen, target)

        if self.state is State.PLAYING:
            self.draw_particles()
            self.draw_hud()
            pygame.draw.circle(self.screen, TEXT, target, 11, 2)
            pygame.draw.circle(self.screen, TEXT, target, 2)
        else:
            self.screen.blit(self.overlay, (0, 0))
            self.draw_particles()
            self.draw_screen_text()

    def draw_particles(self):
        for particle in self.particles:
            particle.draw(self.screen)

    def draw_hud(self):
        self.draw_text(f"Round {self.round} / {TOTAL_ROUNDS}", 36, TEXT, 36)

        if self.player.idle_time >= CAMPING_WARNING:
            remaining = 1 - self.player.idle_time / CAMPING_LIMIT
            bar = pygame.Rect(0, 0, 240 * remaining, 8)
            bar.center = (WIDTH // 2, 100)
            self.draw_text("Keep moving!", 28, RED, 76)
            pygame.draw.rect(self.screen, RED, bar, border_radius=4)

    def draw_screen_text(self):
        accuracy = 100 * self.hits / self.shots if self.shots else 0
        stats = f"Time {self.run_time:.1f}s     Accuracy {accuracy:.0f}%"
        title, color, lines = {
            State.MENU: ("SHAPE SHOOTER", BLUE, [
                f"Survive {TOTAL_ROUNDS} rounds. Never stop moving.",
                "",
                "Move: WASD or arrow keys",
                "Aim: mouse     Shoot: click or Space",
                "Pause: P     Restart: R",
                "",
                "Press Space or click to start",
            ]),
            State.PAUSED: ("PAUSED", TEXT, [
                "Space: resume     R: restart     Esc: quit",
            ]),
            State.WON: ("YOU WIN!", YELLOW, [
                f"All {TOTAL_ROUNDS} rounds cleared.",
                stats,
                "",
                "Press Space or click to play again",
            ]),
            State.LOST: ("GAME OVER", RED, [
                self.lose_reason,
                f"Reached round {self.round} of {TOTAL_ROUNDS}",
                stats,
                "",
                "Press Space or click to try again",
            ]),
        }[self.state]

        self.draw_text(title, 84, color, 270)
        for i, line in enumerate(lines):
            is_prompt = i == len(lines) - 1
            self.draw_text(line, 28, TEXT if is_prompt else MUTED, 350 + i * 36)

    def draw_text(self, text, size, color, y):
        image = self.fonts[size].render(text, True, color)
        self.screen.blit(image, image.get_rect(center=(WIDTH // 2, y)))


def main():
    pygame.init()
    pygame.display.set_caption("Shape Shooter")
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED)
    clock = pygame.time.Clock()
    game = Game(screen)

    while game.running:
        dt = min(clock.tick(FPS) / 1000, MAX_FRAME_TIME)
        for event in pygame.event.get():
            game.handle_event(event)

        target = Vector2(pygame.mouse.get_pos())
        game.update(dt, game.read_movement(), game.read_fire(), target)
        game.draw(target)
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
