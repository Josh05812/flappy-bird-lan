"""All menu, lobby, HUD, pause, and results screen renderers."""

from __future__ import annotations

import math
import pygame

from assets import (
    Button,
    EnvironmentRenderer,
    draw_bird,
    draw_pipes,
)
from game_core import PlayerState, rank_players
from settings import (
    BLACK,
    GROUND_Y,
    HEIGHT,
    PLAYER_COLOR_PALETTE,
    WHITE,
    WIDTH,
    LobbySettings,
    format_timer,
)


def draw_panel(surface: pygame.Surface, rect: pygame.Rect, radius: int = 26) -> None:
    shadow = rect.copy()
    shadow.y += 9
    pygame.draw.rect(surface, (65, 133, 164), shadow, border_radius=radius)
    pygame.draw.rect(surface, (244, 250, 255), rect, border_radius=radius)
    pygame.draw.rect(surface, WHITE, rect, 4, border_radius=radius)


def draw_color_swatch(surface: pygame.Surface, center: tuple[int, int], color_name: str, radius: int = 10) -> None:
    col = PLAYER_COLOR_PALETTE.get(color_name, ((255, 210, 65),))[0]
    pygame.draw.circle(surface, BLACK, center, radius + 2)
    pygame.draw.circle(surface, col, center, radius)


def draw_text_input(
    surface: pygame.Surface,
    rect: pygame.Rect,
    value: str,
    placeholder: str,
    active: bool,
    font: pygame.font.Font,
) -> None:
    border_col = (55, 125, 172) if active else (165, 190, 210)
    pygame.draw.rect(surface, WHITE, rect, border_radius=12)
    pygame.draw.rect(surface, border_col, rect, 3, border_radius=12)
    display = value if value else placeholder
    col = BLACK if value else (140, 160, 175)
    txt = font.render(display, True, col)
    surface.blit(txt, (rect.x + 14, rect.y + (rect.height - txt.get_height()) // 2))


def draw_main_menu(
    surface: pygame.Surface,
    env: EnvironmentRenderer,
    fonts: dict[str, pygame.font.Font],
    mouse_pos: tuple[int, int],
    dt: float,
    menu_time: float,
    ground_offset: float,
    buttons: dict[str, Button],
) -> None:
    env.draw_environment(surface, dt)
    panel = pygame.Rect(WIDTH // 2 - 270, 95, 540, 520)
    draw_panel(surface, panel, 28)

    title = fonts["title"].render("FLAPPY BIRD", True, (55, 125, 172))
    surface.blit(title, title.get_rect(center=(WIDTH // 2, 170)))
    sub = fonts["small"].render("THE CLASSIC FLYING CHALLENGE", True, (105, 145, 164))
    surface.blit(sub, sub.get_rect(center=(WIDTH // 2, 222)))

    bob = math.sin(menu_time * 3) * 9
    draw_bird(surface, WIDTH // 2, 290, math.sin(menu_time * 3) * 100, bob, "Yellow")

    for key in ("singleplayer", "multiplayer", "exit"):
        buttons[key].draw(surface, mouse_pos, fonts["medium"])

    env.draw_ground(surface, ground_offset)


def draw_multiplayer_menu(
    surface: pygame.Surface,
    env: EnvironmentRenderer,
    fonts: dict[str, pygame.font.Font],
    mouse_pos: tuple[int, int],
    dt: float,
    ground_offset: float,
    buttons: dict[str, Button],
) -> None:
    env.draw_environment(surface, dt)
    panel = pygame.Rect(WIDTH // 2 - 270, 95, 540, 520)
    draw_panel(surface, panel, 28)

    title = fonts["large"].render("MULTIPLAYER", True, (55, 125, 172))
    surface.blit(title, title.get_rect(center=(WIDTH // 2, 165)))

    for key in ("lan_host", "local_host", "join_game", "mp_back"):
        buttons[key].draw(surface, mouse_pos, fonts["medium"])

    env.draw_ground(surface, ground_offset)


def draw_singleplayer_death(
    surface: pygame.Surface,
    blurred_bg: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    mouse_pos: tuple[int, int],
    score: int,
    best_score: int,
    buttons: dict[str, Button],
    status_msg: str = "",
) -> pygame.Rect:
    """Draw singleplayer death screen and return the results frame rect for Share capture."""
    surface.blit(blurred_bg, (0, 0))
    panel = pygame.Rect(WIDTH // 2 - 255, 125, 510, 470)
    draw_panel(surface, panel, 25)

    title = fonts["large"].render("GAME OVER", True, (220, 85, 75))
    surface.blit(title, title.get_rect(center=(WIDTH // 2, 200)))

    lbl = fonts["small"].render("YOUR SCORE", True, (115, 145, 165))
    surface.blit(lbl, lbl.get_rect(center=(WIDTH // 2, 265)))

    val = fonts["title"].render(str(score), True, (65, 130, 180))
    surface.blit(val, val.get_rect(center=(WIDTH // 2, 330)))

    best = fonts["small"].render(f"BEST SCORE: {best_score}", True, (105, 140, 160))
    surface.blit(best, best.get_rect(center=(WIDTH // 2, 385)))

    for key in ("sp_retry", "sp_home", "sp_share"):
        buttons[key].draw(surface, mouse_pos, fonts["small_bold"])

    if status_msg:
        msg_surf = fonts["tiny_bold"].render(status_msg, True, (55, 125, 172))
        surface.blit(msg_surf, msg_surf.get_rect(center=(WIDTH // 2, panel.bottom - 24)))

    return panel


def draw_pause_overlay(
    surface: pygame.Surface,
    blurred_bg: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    mouse_pos: tuple[int, int],
    is_host_mp: bool,
    buttons: dict[str, Button],
) -> None:
    surface.blit(blurred_bg, (0, 0))
    panel_h = 370 if is_host_mp else 300
    panel = pygame.Rect(WIDTH // 2 - 210, HEIGHT // 2 - panel_h // 2, 420, panel_h)
    draw_panel(surface, panel, 25)

    title = fonts["large"].render("PAUSED", True, (55, 125, 172))
    surface.blit(title, title.get_rect(center=(WIDTH // 2, panel.y + 62)))

    keys = ["pause_resume", "pause_stop", "pause_exit"] if is_host_mp else ["pause_resume", "pause_exit"]
    for k in keys:
        buttons[k].draw(surface, mouse_pos, fonts["medium"])


def draw_position_bar(
    surface: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    players: list[PlayerState],
    local_player_id: str | None,
) -> None:
    ranked = rank_players(players)
    box_w = 230
    row_h = 26
    box_h = 16 + len(ranked) * row_h
    box = pygame.Rect(WIDTH - box_w - 16, 16, box_w, box_h)

    bg = pygame.Surface((box.width, box.height), pygame.SRCALPHA)
    bg.fill((15, 35, 55, 155))
    surface.blit(bg, box.topleft)
    pygame.draw.rect(surface, WHITE, box, 2, border_radius=10)

    for idx, p in enumerate(ranked):
        y = box.y + 8 + idx * row_h
        is_me = p.player_id == local_player_id
        if is_me:
            hi = pygame.Rect(box.x + 5, y - 1, box.width - 10, row_h - 2)
            pygame.draw.rect(surface, (55, 125, 195), hi, border_radius=6)
        draw_color_swatch(surface, (box.x + 20, y + 11), p.color, 7)
        status = ""
        if p.finished_rank is not None:
            status = f" TOP{p.finished_rank}"
        elif p.eliminated:
            status = " OUT"
        label = f"{idx + 1}. {p.name[:10]} ({p.adjusted_score}){status}"
        txt = fonts["tiny_bold" if is_me else "tiny"].render(label, True, WHITE)
        surface.blit(txt, (box.x + 34, y + 2))


def draw_lives_hud(
    surface: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    lives: int | None,
    y_pos: int = HEIGHT - 34,
) -> None:
    text = "♥ INF" if lives is None else f"♥ X{lives}"
    shadow = fonts["medium"].render(text, True, (40, 80, 110))
    fg = fonts["medium"].render(text, True, (255, 95, 105))
    surface.blit(shadow, shadow.get_rect(center=(WIDTH // 2 + 2, y_pos + 2)))
    surface.blit(fg, fg.get_rect(center=(WIDTH // 2, y_pos)))


def draw_perf_hud(
    surface: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    settings: LobbySettings,
    fps: float,
    ping_ms: int | None,
    timer_seconds: float,
) -> None:
    # Timer top-left
    t_str = format_timer(timer_seconds)
    t_shadow = fonts["medium"].render(t_str, True, (40, 80, 110))
    t_fg = fonts["medium"].render(t_str, True, WHITE)
    surface.blit(t_shadow, (18, 16))
    surface.blit(t_fg, (16, 14))

    y = 54
    if settings.show_fps:
        fps_txt = fonts["tiny_bold"].render(f"FPS: {int(fps)}", True, WHITE)
        surface.blit(fps_txt, (16, y))
        y += 22
    if settings.show_ping:
        ping_str = "Ping: N/A" if ping_ms is None else f"Ping: {ping_ms} ms"
        ping_txt = fonts["tiny_bold"].render(ping_str, True, WHITE)
        surface.blit(ping_txt, (16, y))


def compute_local_grid(count: int) -> tuple[int, int]:
    """Return (cols, rows) for 1..8 local players."""
    if count <= 1:
        return (1, 1)
    if count == 2:
        return (2, 1)
    if count <= 4:
        return (2, 2)
    if count <= 6:
        return (3, 2)
    return (4, 2)


def draw_local_multiplayer_view(
    surface: pygame.Surface,
    env: EnvironmentRenderer,
    fonts: dict[str, pygame.font.Font],
    players: list[PlayerState],
    settings: LobbySettings,
    dt: float,
    fps: float,
    remaining_time: float,
) -> None:
    """Render independent playfields for up to 8 local players."""
    cols, rows = compute_local_grid(len(players))
    cell_w = WIDTH // cols
    cell_h = HEIGHT // rows
    pipe_gap = settings.effective_pipe_gap()

    # Reusable virtual canvas
    cell_canvas = pygame.Surface((WIDTH, HEIGHT)).convert()

    for idx, p in enumerate(players):
        r = idx // cols
        c = idx % cols
        dest_rect = pygame.Rect(c * cell_w, r * cell_h, cell_w, cell_h)

        env.draw_environment(cell_canvas, dt if idx == 0 else 0.0)
        draw_pipes(cell_canvas, p.pipes, pipe_gap)
        env.draw_ground(cell_canvas, p.ground_offset)
        alpha = 140 if p.invuln_timer > 0 and int(p.invuln_timer * 10) % 2 == 0 else 255
        if not p.eliminated:
            draw_bird(cell_canvas, p.bird_x, p.bird_y, p.bird_velocity, 0.0, p.color, alpha=alpha)

        # Player tag & score inside playfield
        score_txt = fonts["large"].render(str(p.adjusted_score), True, WHITE)
        cell_canvas.blit(score_txt, score_txt.get_rect(center=(WIDTH // 2, 70)))

        lives_str = "♥ INF" if p.lives is None else f"♥ X{p.lives}"
        tag = fonts["medium"].render(f"{p.name} ({p.color})  {lives_str}", True, WHITE)
        cell_canvas.blit(tag, (24, GROUND_Y + 25))

        if p.eliminated:
            ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            ov.fill((15, 35, 55, 145))
            cell_canvas.blit(ov, (0, 0))
            out_txt = fonts["large"].render("ELIMINATED", True, (235, 95, 85))
            cell_canvas.blit(out_txt, out_txt.get_rect(center=(WIDTH // 2, HEIGHT // 2)))
        elif p.finished_rank is not None:
            ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            ov.fill((15, 55, 35, 120))
            cell_canvas.blit(ov, (0, 0))
            fin_txt = fonts["large"].render(f"FINISHED TOP {p.finished_rank}", True, WHITE)
            cell_canvas.blit(fin_txt, fin_txt.get_rect(center=(WIDTH // 2, HEIGHT // 2)))

        scaled = pygame.transform.smoothscale(cell_canvas, (cell_w, cell_h))
        surface.blit(scaled, dest_rect.topleft)
        pygame.draw.rect(surface, WHITE, dest_rect, 2)

    draw_perf_hud(surface, fonts, settings, fps, None, remaining_time)


def draw_sudden_death_view(
    surface: pygame.Surface,
    env: EnvironmentRenderer,
    fonts: dict[str, pygame.font.Font],
    duel_players: tuple[PlayerState, PlayerState],
    settings: LobbySettings,
    duel_countdown: float,
    dt: float,
) -> None:
    """Render 1v1 Sudden Death side-by-side so duelists & spectators see both."""
    pipe_gap = settings.effective_pipe_gap()
    cell_w = WIDTH // 2
    cell_canvas = pygame.Surface((WIDTH, HEIGHT)).convert()

    for idx, p in enumerate(duel_players):
        env.draw_environment(cell_canvas, dt if idx == 0 else 0.0)
        draw_pipes(cell_canvas, p.pipes, pipe_gap)
        env.draw_ground(cell_canvas, p.ground_offset)
        draw_bird(cell_canvas, p.bird_x, p.bird_y, p.bird_velocity, 0.0, p.color)

        hdr = fonts["large"].render(f"{p.name} (♥ X1)", True, WHITE)
        cell_canvas.blit(hdr, hdr.get_rect(center=(WIDTH // 2, 70)))

        scaled = pygame.transform.smoothscale(cell_canvas, (cell_w, HEIGHT))
        surface.blit(scaled, (idx * cell_w, 0))
        pygame.draw.rect(surface, WHITE, (idx * cell_w, 0, cell_w, HEIGHT), 3)

    banner = fonts["medium"].render("1v1 SUDDEN DEATH!", True, (255, 220, 80))
    surface.blit(banner, banner.get_rect(center=(WIDTH // 2, 28)))
    if duel_countdown > 0:
        cd = fonts["title"].render(str(math.ceil(duel_countdown)), True, WHITE)
        surface.blit(cd, cd.get_rect(center=(WIDTH // 2, HEIGHT // 2)))


def draw_multiplayer_results(
    surface: pygame.Surface,
    blurred_bg: pygame.Surface,
    fonts: dict[str, pygame.font.Font],
    mouse_pos: tuple[int, int],
    ranked_players: list[PlayerState],
    settings: LobbySettings,
    rematch_votes: dict[str, bool],
    human_count: int,
    buttons: dict[str, Button],
    status_msg: str = "",
) -> pygame.Rect:
    surface.blit(blurred_bg, (0, 0))
    panel = pygame.Rect(WIDTH // 2 - 300, 85, 600, 550)
    draw_panel(surface, panel, 28)

    title = fonts["large"].render("MATCH RESULTS", True, (55, 125, 172))
    surface.blit(title, title.get_rect(center=(WIDTH // 2, 145)))

    top_three = ranked_players[:3]
    y = 205
    for idx, p in enumerate(top_three):
        row = pygame.Rect(panel.x + 40, y, panel.width - 80, 64)
        pygame.draw.rect(surface, WHITE, row, border_radius=14)
        pygame.draw.rect(surface, (185, 210, 228), row, 2, border_radius=14)

        top_lbl = fonts["medium"].render(f"TOP {idx + 1}", True, (55, 125, 172))
        surface.blit(top_lbl, (row.x + 16, row.y + 16))
        draw_color_swatch(surface, (row.x + 125, row.y + 32), p.color, 12)
        name_txt = fonts["small_bold"].render(f"{p.name} ({p.color})", True, BLACK)
        surface.blit(name_txt, (row.x + 148, row.y + 18))

        score_str = f"{p.adjusted_score} pts"
        if p.join_penalty < 0:
            score_str += f" ({p.join_penalty})"
        sc_txt = fonts["small_bold"].render(score_str, True, (65, 130, 180))
        surface.blit(sc_txt, sc_txt.get_rect(midright=(row.right - 18, row.centery)))
        y += 76

    if settings.rematch_voting:
        yes_votes = sum(1 for v in rematch_votes.values() if v)
        no_votes = sum(1 for v in rematch_votes.values() if not v)
        v_txt = fonts["small"].render(
            f"Rematch Votes: Yes {yes_votes} / No {no_votes} (of {human_count})",
            True,
            (85, 125, 150),
        )
        surface.blit(v_txt, v_txt.get_rect(center=(WIDTH // 2, 455)))

    for key in ("res_rematch", "res_share", "res_leave"):
        buttons[key].draw(surface, mouse_pos, fonts["small_bold"])

    if settings.rematch_voting and "res_vote_no" in buttons:
        buttons["res_vote_no"].draw(surface, mouse_pos, fonts["tiny_bold"])

    if status_msg:
        st = fonts["tiny_bold"].render(status_msg, True, (55, 125, 172))
        surface.blit(st, st.get_rect(center=(WIDTH // 2, panel.bottom - 20)))

    return panel
