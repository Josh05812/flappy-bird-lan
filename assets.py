"""Preserved original artwork, rendering helpers, UI widgets, blur, and clipboard."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import io
import random
import pygame
import pygame.gfxdraw

from settings import (
    BLACK,
    GREEN,
    GREEN_DARK,
    GREEN_LIGHT,
    GROUND_Y,
    HEIGHT,
    ORANGE,
    PIPE_WIDTH,
    PLAYER_COLOR_PALETTE,
    RENDER_SCALE,
    SCALE,
    WHITE,
    WIDTH,
    YELLOW,
)

# ============================================================
# FONTS
# ============================================================

def init_fonts() -> dict[str, pygame.font.Font]:
    return {
        "title": pygame.font.SysFont("arial", 76, bold=True),
        "large": pygame.font.SysFont("arial", 54, bold=True),
        "medium": pygame.font.SysFont("arial", 30, bold=True),
        "small": pygame.font.SysFont("arial", 21),
        "small_bold": pygame.font.SysFont("arial", 21, bold=True),
        "tiny": pygame.font.SysFont("arial", 17),
        "tiny_bold": pygame.font.SysFont("arial", 17, bold=True),
    }


# ============================================================
# ANTIALIASING
# ============================================================

def aa_ellipse(surface: pygame.Surface, color: tuple[int, int, int], rect: tuple[int, int, int, int]) -> None:
    x, y, w, h = [int(v) for v in rect]
    if w < 2 or h < 2:
        return
    pygame.gfxdraw.filled_ellipse(
        surface, x + w // 2, y + h // 2, max(1, w // 2), max(1, h // 2), color
    )
    pygame.gfxdraw.aaellipse(
        surface, x + w // 2, y + h // 2, max(1, w // 2), max(1, h // 2), color
    )


def aa_circle(
    surface: pygame.Surface, color: tuple[int, int, int], position: tuple[int, int], radius: int
) -> None:
    x, y = map(int, position)
    radius = max(1, int(radius))
    pygame.gfxdraw.filled_circle(surface, x, y, radius, color)
    pygame.gfxdraw.aacircle(surface, x, y, radius, color)


# ============================================================
# BACKGROUND & CLOUDS
# ============================================================

def create_background() -> pygame.Surface:
    bg = pygame.Surface((WIDTH, HEIGHT))
    top = (76, 172, 238)
    bottom = (205, 239, 255)
    for y in range(HEIGHT):
        t = y / HEIGHT
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        pygame.draw.line(bg, color, (0, y), (WIDTH, y))

    aa_circle(bg, (255, 239, 155), (1050, 130), 68)
    aa_circle(bg, (255, 247, 190), (1050, 130), 54)
    aa_ellipse(bg, (146, 216, 170), (-150, 425, 800, 360))
    aa_ellipse(bg, (115, 200, 150), (350, 440, 850, 330))
    aa_ellipse(bg, (155, 221, 165), (800, 450, 700, 300))
    return bg


class EnvironmentRenderer:
    """Preserves original sky, clouds, and scrolling ground texture."""

    GROUND_SCALE = 2
    GROUND_TEXTURE_WIDTH = 2400
    GROUND_TEXTURE_HEIGHT = 200

    def __init__(self) -> None:
        self.background = create_background()
        self.clouds = [
            [100.0, 145, 0.35, 1.0],
            [450.0, 95, 0.22, 0.85],
            [790.0, 225, 0.30, 1.1],
            [1150.0, 160, 0.25, 0.9],
            [1500.0, 110, 0.20, 1.0],
        ]
        self.cloud_surface = pygame.Surface(
            (WIDTH * RENDER_SCALE, HEIGHT * RENDER_SCALE), pygame.SRCALPHA
        )
        self.cloud_scaled = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

        self.ground_texture = pygame.Surface(
            (self.GROUND_TEXTURE_WIDTH, self.GROUND_TEXTURE_HEIGHT)
        )
        self.ground_texture.fill((222, 192, 119))
        pygame.draw.rect(
            self.ground_texture, (103, 205, 93), (0, 0, self.GROUND_TEXTURE_WIDTH, 36)
        )
        pygame.draw.rect(
            self.ground_texture, (76, 174, 76), (0, 36, self.GROUND_TEXTURE_WIDTH, 10)
        )
        for x in range(0, self.GROUND_TEXTURE_WIDTH, 90):
            pygame.draw.aaline(self.ground_texture, (61, 157, 73), (x, 7), (x - 10, 0))
        for x in range(0, self.GROUND_TEXTURE_WIDTH, 120):
            pygame.draw.aaline(self.ground_texture, (192, 158, 95), (x, 70), (x - 50, 200))
            pygame.draw.aaline(
                self.ground_texture, (192, 158, 95), (x + 60, 110), (x + 35, 200)
            )

        self.ground_strip = pygame.Surface(
            (WIDTH * self.GROUND_SCALE, self.GROUND_TEXTURE_HEIGHT)
        )
        self.ground_scaled = pygame.Surface(
            (WIDTH, self.GROUND_TEXTURE_HEIGHT // self.GROUND_SCALE)
        )

    @staticmethod
    def _draw_cloud(surface: pygame.Surface, x: float, y: float, scale: float) -> None:
        s = RENDER_SCALE
        rx = round(x * s)
        ry = round(y * s)
        sc = scale * s
        pygame.draw.ellipse(surface, WHITE, (rx, ry + 15 * sc, 105 * sc, 35 * sc))
        pygame.draw.circle(surface, WHITE, (round(rx + 25 * sc), round(ry + 17 * sc)), round(22 * sc))
        pygame.draw.circle(surface, WHITE, (round(rx + 52 * sc), ry), round(29 * sc))
        pygame.draw.circle(surface, WHITE, (round(rx + 80 * sc), round(ry + 17 * sc)), round(22 * sc))

    def draw_environment(self, surface: pygame.Surface, dt: float) -> None:
        surface.blit(self.background, (0, 0))
        self.cloud_surface.fill((0, 0, 0, 0))
        for cloud in self.clouds:
            cloud[0] -= 18 * cloud[2] * dt
            if cloud[0] < -180:
                cloud[0] = WIDTH + random.randint(100, 400)
            self._draw_cloud(self.cloud_surface, cloud[0], cloud[1], cloud[3])
        pygame.transform.smoothscale(self.cloud_surface, (WIDTH, HEIGHT), self.cloud_scaled)
        surface.blit(self.cloud_scaled, (0, 0))

    def draw_ground(self, surface: pygame.Surface, offset: float) -> None:
        source_x = round(offset * self.GROUND_SCALE) % self.GROUND_TEXTURE_WIDTH
        remaining = WIDTH * self.GROUND_SCALE
        destination_x = 0
        while remaining > 0:
            available = self.GROUND_TEXTURE_WIDTH - source_x
            amount = min(remaining, available)
            part = self.ground_texture.subsurface(
                (source_x, 0, amount, self.GROUND_TEXTURE_HEIGHT)
            )
            self.ground_strip.blit(part, (destination_x, 0))
            destination_x += amount
            remaining -= amount
            source_x = 0
        pygame.transform.smoothscale(
            self.ground_strip,
            (WIDTH, self.GROUND_TEXTURE_HEIGHT // self.GROUND_SCALE),
            self.ground_scaled,
        )
        surface.blit(self.ground_scaled, (0, GROUND_Y))


# ============================================================
# BIRD SPRITES (ORIGINAL YELLOW + COLORED VARIANTS)
# ============================================================

_bird_cache: dict[str, pygame.Surface] = {}


def create_bird_surface(color_name: str = "Yellow") -> pygame.Surface:
    if color_name in _bird_cache:
        return _bird_cache[color_name]

    bird = pygame.Surface((76 * SCALE, 60 * SCALE), pygame.SRCALPHA)

    def p(v: int) -> int:
        return int(v * SCALE)

    if color_name == "Yellow" or color_name not in PLAYER_COLOR_PALETTE:
        main_col = YELLOW
        shadow_col = (220, 155, 38)
        highlight_col = (255, 230, 115)
        wing_shadow = (195, 130, 35)
        wing_main = (235, 169, 42)
        wing_hi = (250, 195, 75)
    else:
        main_col, shadow_col, highlight_col = PLAYER_COLOR_PALETTE[color_name]
        wing_shadow = tuple(max(0, c - 25) for c in shadow_col)
        wing_main = tuple(max(0, c - 15) for c in main_col)
        wing_hi = highlight_col

    pygame.draw.polygon(bird, ORANGE, [(p(12), p(31)), (p(1), p(23)), (p(4), p(39))])
    pygame.draw.ellipse(bird, shadow_col, (p(9), p(10), p(56), p(44)))
    pygame.draw.ellipse(bird, main_col, (p(11), p(11), p(53), p(41)))
    pygame.draw.ellipse(bird, highlight_col, (p(17), p(14), p(34), p(17)))
    pygame.draw.ellipse(bird, wing_shadow, (p(12), p(28), p(33), p(21)))
    pygame.draw.ellipse(bird, wing_main, (p(14), p(29), p(29), p(17)))
    pygame.draw.ellipse(bird, wing_hi, (p(18), p(31), p(20), p(7)))
    pygame.draw.circle(bird, WHITE, (p(53), p(22)), p(9))
    pygame.draw.circle(bird, BLACK, (p(57), p(22)), p(5))
    pygame.draw.circle(bird, WHITE, (p(58), p(20)), p(2))
    pygame.draw.polygon(bird, ORANGE, [(p(58), p(32)), (p(76), p(38)), (p(59), p(44))])

    _bird_cache[color_name] = bird
    return bird


def draw_bird(
    surface: pygame.Surface,
    x: float,
    y: float,
    velocity: float = 0.0,
    bob: float = 0.0,
    color_name: str = "Yellow",
    alpha: int = 255,
) -> None:
    rotation = max(-35, min(65, -velocity * 0.055))
    rotated = pygame.transform.rotate(create_bird_surface(color_name), rotation)
    size = (
        max(1, round(rotated.get_width() / SCALE)),
        max(1, round(rotated.get_height() / SCALE)),
    )
    smooth_bird = pygame.transform.smoothscale(rotated, size)
    if alpha < 255:
        smooth_bird.set_alpha(alpha)
    rect = smooth_bird.get_rect(center=(round(x), round(y + bob)))
    surface.blit(smooth_bird, rect)


# ============================================================
# PIPES
# ============================================================

def draw_pipe_piece(
    surface: pygame.Surface,
    rect: pygame.Rect,
    is_top: bool,
    pipe_width: int = PIPE_WIDTH,
) -> None:
    if rect.height <= 0:
        return
    pygame.draw.rect(surface, GREEN, rect)
    pygame.draw.rect(surface, GREEN_DARK, rect, 4)
    pygame.draw.rect(
        surface, GREEN_LIGHT, (rect.x + 12, rect.y + 5, 13, max(0, rect.height - 10))
    )
    pygame.draw.rect(
        surface, (57, 160, 73), (rect.right - 17, rect.y + 5, 12, max(0, rect.height - 10))
    )

    cap_height = 28
    cap_width = pipe_width + 14
    if is_top:
        cap_rect = pygame.Rect(rect.x - 7, rect.bottom - cap_height, cap_width, cap_height)
    else:
        cap_rect = pygame.Rect(rect.x - 7, rect.y, cap_width, cap_height)

    pygame.draw.rect(surface, GREEN, cap_rect, border_radius=5)
    pygame.draw.rect(surface, GREEN_DARK, cap_rect, 4, border_radius=5)
    pygame.draw.line(
        surface,
        GREEN_LIGHT,
        (cap_rect.x + 13, cap_rect.y + 5),
        (cap_rect.x + 13, cap_rect.bottom - 5),
        5,
    )


def draw_pipes(
    surface: pygame.Surface,
    pipes: list[dict],
    pipe_gap: int,
    pipe_width: int = PIPE_WIDTH,
    ground_y: int = GROUND_Y,
) -> None:
    for pipe in pipes:
        x = round(pipe["x"])
        gap_y = pipe["gap_y"]
        top_rect = pygame.Rect(x, 0, pipe_width, gap_y - pipe_gap // 2)
        bottom_rect = pygame.Rect(
            x, gap_y + pipe_gap // 2, pipe_width, ground_y - (gap_y + pipe_gap // 2)
        )
        draw_pipe_piece(surface, top_rect, True, pipe_width)
        draw_pipe_piece(surface, bottom_rect, False, pipe_width)


# ============================================================
# UI WIDGETS & BLUR
# ============================================================

class Button:
    """Original rounded button with shadow and hover highlight."""

    def __init__(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        text: str,
        color: tuple[int, int, int],
        font: pygame.font.Font | None = None,
    ) -> None:
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.color = color
        self.font = font
        self.enabled = True

    def draw(
        self,
        surface: pygame.Surface,
        mouse_position: tuple[int, int],
        default_font: pygame.font.Font,
    ) -> None:
        hovered = self.enabled and self.rect.collidepoint(mouse_position)
        color = self.color if self.enabled else (130, 145, 160)
        if hovered:
            color = tuple(min(255, c + 22) for c in color)

        shadow = self.rect.copy()
        shadow.y += 7
        pygame.draw.rect(surface, (35, 90, 110), shadow, border_radius=15)
        pygame.draw.rect(surface, color, self.rect, border_radius=15)
        pygame.draw.rect(surface, WHITE, self.rect, 3, border_radius=15)

        used_font = self.font or default_font
        text_surf = used_font.render(self.text, True, WHITE)
        surface.blit(text_surf, text_surf.get_rect(center=self.rect.center))

    def clicked(self, position: tuple[int, int]) -> bool:
        return self.enabled and self.rect.collidepoint(position)


def blur_surface(surface: pygame.Surface, factor: int = 10) -> pygame.Surface:
    """Fast smooth blur of a surface for pause and results overlays."""
    w, h = surface.get_size()
    small_w = max(1, w // factor)
    small_h = max(1, h // factor)
    down = pygame.transform.smoothscale(surface, (small_w, small_h))
    up = pygame.transform.smoothscale(down, (w, h))
    overlay = pygame.Surface((w, h), pygame.SRCALPHA)
    overlay.fill((15, 35, 55, 115))
    up.blit(overlay, (0, 0))
    return up


# ============================================================
# WINDOWS CLIPBOARD IMAGE COPY
# ============================================================

def copy_surface_to_clipboard(surface: pygame.Surface) -> tuple[bool, str]:
    """Copy a pygame Surface directly to the Windows clipboard as CF_DIB."""
    try:
        buf = io.BytesIO()
        pygame.image.save(surface, buf, "BMP")
        bmp_bytes = buf.getvalue()
        if len(bmp_bytes) <= 14:
            return False, "Failed to encode screenshot."
        dib_data = bmp_bytes[14:]  # Strip 14-byte BITMAPFILEHEADER

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = wintypes.LPVOID
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]

        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.EmptyClipboard.restype = wintypes.BOOL
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.SetClipboardData.restype = wintypes.HANDLE
        user32.CloseClipboard.restype = wintypes.BOOL

        GMEM_MOVEABLE = 0x0002
        CF_DIB = 8

        h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib_data))
        if not h_mem:
            return False, "Clipboard memory allocation failed."

        ptr = kernel32.GlobalLock(h_mem)
        if not ptr:
            kernel32.GlobalFree(h_mem)
            return False, "Clipboard memory lock failed."

        ctypes.memmove(ptr, dib_data, len(dib_data))
        kernel32.GlobalUnlock(h_mem)

        if not user32.OpenClipboard(None):
            kernel32.GlobalFree(h_mem)
            return False, "Could not open Windows clipboard."

        try:
            user32.EmptyClipboard()
            if not user32.SetClipboardData(CF_DIB, h_mem):
                kernel32.GlobalFree(h_mem)
                return False, "Failed to write image to clipboard."
        finally:
            user32.CloseClipboard()

        return True, "Screenshot copied to clipboard!"
    except Exception as exc:
        return False, f"Clipboard error: {exc}"
