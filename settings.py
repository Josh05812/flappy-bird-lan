"""Configuration dataclasses, constants, color palette, and name validation."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import pygame

# Virtual resolution (preserved from original game)
WIDTH, HEIGHT = 1280, 720
GROUND_Y = 620

# Base physics constants (preserved from original game)
BASE_GRAVITY = 1450.0
FLAP_STRENGTH = -470.0
BASE_PIPE_SPEED = 280.0
BASE_PIPE_GAP = 205
PIPE_WIDTH = 90
BASE_PIPE_INTERVAL = 1.65

SCALE = 4
RENDER_SCALE = 2

# Original palette
WHITE = (255, 255, 255)
BLACK = (25, 35, 48)
GREEN = (77, 190, 91)
GREEN_DARK = (40, 135, 62)
GREEN_LIGHT = (120, 225, 112)
YELLOW = (255, 210, 65)
ORANGE = (245, 145, 45)

# Player colors: Host is ALWAYS Red; joining players pick from the other 8
HOST_COLOR_NAME = "Red"
JOIN_COLOR_NAMES = [
    "Blue",
    "Green",
    "Pink",
    "Brown",
    "Yellow",
    "Violet",
    "Lime",
    "Cyan",
]

PLAYER_COLOR_PALETTE: dict[str, tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = {
    # name: (main_body, shadow_body, highlight_body)
    "Red": ((230, 70, 70), (175, 42, 42), (255, 135, 125)),
    "Blue": ((65, 145, 235), (42, 100, 178), (130, 190, 255)),
    "Green": ((72, 190, 92), (45, 135, 62), (135, 230, 145)),
    "Pink": ((240, 115, 185), (185, 72, 135), (255, 175, 220)),
    "Brown": ((165, 112, 70), (118, 75, 42), (205, 155, 112)),
    "Yellow": ((255, 210, 65), (220, 155, 38), (255, 230, 115)),
    "Violet": ((155, 95, 225), (110, 60, 175), (195, 150, 250)),
    "Lime": ((165, 225, 55), (118, 170, 32), (205, 245, 125)),
    "Cyan": ((55, 205, 215), (35, 148, 160), (130, 238, 245)),
}

BOT_NAMES = [
    "Bob",
    "Guest058",
    "John",
    "Damian",
    "Glenn",
    "Viccer",
    "Blaze",
    "TrippleT",
    "TorrinTheTitan",
]
BOT_DIFFICULTIES = ["Noob", "Pro", "Hacker", "God"]

PIPE_SPEED_PRESETS = {
    "Slow": 200.0,
    "Normal": 280.0,
    "Fast": 370.0,
}

PIPE_GAP_PRESETS = {
    "Very Easy": 275,
    "Easy": 240,
    "Normal": 205,
    "Hard": 170,
    "Extreme": 140,
}

FPS_LIMIT_OPTIONS = [30, 60, 120, 144, 240, 0]  # 0 = Unlimited
WIN_CONDITIONS = ["First to Finish", "Highest Score", "Last Alive"]

DEFAULT_LOCAL_KEYS = [
    pygame.K_SPACE,
    pygame.K_UP,
    pygame.K_w,
    pygame.K_RETURN,
    pygame.K_LSHIFT,
    pygame.K_RSHIFT,
    pygame.K_f,
    pygame.K_j,
]

# Prohibited terms for username filtering (lowercase substrings / whole words)
_BANNED_PATTERNS = [
    r"\bn[i1!|]gg[e3a@4]r?s?\b",
    r"\bf[a@4]gg?[o0]t?s?\b",
    r"\bk[i1!]k[e3]s?\b",
    r"\bch[i1!]nks?\b",
    r"\bsp[i1!]c[s]?\b",
    r"\bw[e3]tb[a@4]ck\b",
    r"\btr[a@4]nn[yie1]\b",
    r"\br[e3]t[a@4]rd\b",
    r"\bn[a@4]z[i1!]\b",
    r"\bh[i1!]tl[e3]r\b",
    r"\bkkk\b",
    r"\bwh[o0]r[e3]\b",
    r"\bslut\b",
    r"\bcunt\b",
    r"\bfuck\b",
    r"\bshit\b",
    r"\bbitch\b",
    r"\brape\b",
]
_RESERVED_NAMES = {"system", "host", "server", "admin", "moderator", "mod", "bot"}


def validate_player_name(raw_name: str) -> tuple[bool, str, str]:
    """Validate and clean a player name. Returns (is_valid, cleaned_name, error_msg)."""
    cleaned = re.sub(r"\s+", " ", raw_name.strip())
    if not cleaned:
        return False, "", "Player name cannot be empty."
    if len(cleaned) < 2:
        return False, "", "Player name must be at least 2 characters."
    if len(cleaned) > 16:
        return False, "", "Player name must be 16 characters or fewer."
    if not re.match(r"^[A-Za-z0-9 _.-]+$", cleaned):
        return False, "", "Use only letters, numbers, spaces, _ . -"

    lowered = cleaned.lower()
    if lowered in _RESERVED_NAMES or lowered.startswith("[system]") or lowered.startswith("[host]"):
        return False, "", "That name is reserved and cannot be used."

    compact = re.sub(r"[^a-z0-9]", "", lowered)
    for pattern in _BANNED_PATTERNS:
        if re.search(pattern, lowered) or re.search(pattern, compact):
            return False, "", "That name contains prohibited language."

    return True, cleaned, ""


def format_timer(seconds: float) -> str:
    """Format seconds as M:S:MS (minutes:seconds:milliseconds)."""
    clamped = max(0.0, seconds)
    total_ms = int(round(clamped * 1000))
    minutes = total_ms // 60000
    secs = (total_ms % 60000) // 1000
    ms = total_ms % 1000
    return f"{minutes}:{secs:02d}:{ms:03d}"


@dataclass
class LobbySettings:
    """All host-configurable lobby, gameplay, performance, connection, and match settings."""

    # Basic lobby settings
    max_players: int = 4  # 1-8
    lives: int | None = 3  # 1-99 or None for INF
    score_limit: int | None = 30  # 10-150 or None for INF
    private_lobby: bool = False
    timer_seconds: int = 180  # 60..3600 (1:00:00 .. 60:00:00)
    start_countdown: int = 3  # 3..20
    bots_count: int = 0  # 0..7
    bot_difficulties: list[str] = field(default_factory=lambda: ["Pro"] * 7)

    # Gameplay settings
    game_speed: float = 1.0  # 0.5..3.0
    pipe_speed_mode: str = "Normal"  # Slow / Normal / Fast / Custom
    custom_pipe_speed: float = 280.0
    pipe_gap_mode: str = "Normal"  # Very Easy / Easy / Normal / Hard / Extreme
    gravity_scale: float = 1.0  # 0.5..2.0

    # Performance settings
    show_fps: bool = True
    show_ping: bool = True
    fps_limit: int = 120  # 30, 60, 120, 144, 240, 0 (Unlimited)
    vsync: bool = False

    # Connection settings
    auto_reconnect: bool = True
    allow_joining_mid_game: bool = True

    # Match settings
    win_condition: str = "First to Finish"  # First to Finish / Highest Score / Last Alive
    minimum_finishers: int = 3  # 1..8
    rematch_voting: bool = True
    tie_resolution: str = "1v1 Sudden Death"

    # Local multiplayer keybinds (up to 8 players)
    local_keys: list[int] = field(default_factory=lambda: list(DEFAULT_LOCAL_KEYS))

    def clamp(self) -> None:
        """Ensure all values stay within valid specification bounds."""
        self.max_players = max(1, min(8, int(self.max_players)))
        self.bots_count = max(0, min(self.max_players - 1, min(7, int(self.bots_count))))
        if self.lives is not None:
            self.lives = max(1, int(self.lives))
        if self.score_limit is not None:
            self.score_limit = max(10, min(150, int(self.score_limit)))
        self.timer_seconds = max(60, min(3600, int(self.timer_seconds)))
        self.start_countdown = max(3, min(20, int(self.start_countdown)))
        self.game_speed = round(max(0.5, min(3.0, float(self.game_speed))), 2)
        self.custom_pipe_speed = max(100.0, min(700.0, float(self.custom_pipe_speed)))
        self.gravity_scale = round(max(0.5, min(2.0, float(self.gravity_scale))), 2)
        self.minimum_finishers = max(1, min(8, int(self.minimum_finishers)))
        while len(self.bot_difficulties) < 7:
            self.bot_difficulties.append("Pro")
        while len(self.local_keys) < 8:
            self.local_keys.append(DEFAULT_LOCAL_KEYS[len(self.local_keys)])

    def effective_pipe_speed(self) -> float:
        base = PIPE_SPEED_PRESETS.get(self.pipe_speed_mode, self.custom_pipe_speed)
        return base * self.game_speed

    def effective_pipe_gap(self) -> int:
        return PIPE_GAP_PRESETS.get(self.pipe_gap_mode, BASE_PIPE_GAP)

    def effective_gravity(self) -> float:
        return BASE_GRAVITY * self.gravity_scale * (self.game_speed ** 2)

    def effective_flap_strength(self) -> float:
        return FLAP_STRENGTH * self.game_speed

    def effective_pipe_interval(self) -> float:
        # Keep spatial spacing consistent when pipe speed or game speed changes
        speed_ratio = self.effective_pipe_speed() / BASE_PIPE_SPEED
        return BASE_PIPE_INTERVAL / max(0.25, speed_ratio)

    def to_dict(self) -> dict:
        return {
            "max_players": self.max_players,
            "lives": self.lives,
            "score_limit": self.score_limit,
            "private_lobby": self.private_lobby,
            "timer_seconds": self.timer_seconds,
            "start_countdown": self.start_countdown,
            "bots_count": self.bots_count,
            "bot_difficulties": list(self.bot_difficulties),
            "game_speed": self.game_speed,
            "pipe_speed_mode": self.pipe_speed_mode,
            "custom_pipe_speed": self.custom_pipe_speed,
            "pipe_gap_mode": self.pipe_gap_mode,
            "gravity_scale": self.gravity_scale,
            "show_fps": self.show_fps,
            "show_ping": self.show_ping,
            "fps_limit": self.fps_limit,
            "vsync": self.vsync,
            "auto_reconnect": self.auto_reconnect,
            "allow_joining_mid_game": self.allow_joining_mid_game,
            "win_condition": self.win_condition,
            "minimum_finishers": self.minimum_finishers,
            "rematch_voting": self.rematch_voting,
            "tie_resolution": self.tie_resolution,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LobbySettings":
        obj = cls()
        for key, value in data.items():
            if hasattr(obj, key):
                setattr(obj, key, value)
        obj.clamp()
        return obj
