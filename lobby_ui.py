"""Interactive Host Configuration, Join Game, and Lobby UI screens."""

from __future__ import annotations

import pygame

from assets import Button, EnvironmentRenderer
from game_core import PlayerState
from settings import (
    BLACK,
    BOT_DIFFICULTIES,
    FPS_LIMIT_OPTIONS,
    HEIGHT,
    PLAYER_COLOR_PALETTE,
    WHITE,
    WIDTH,
    WIN_CONDITIONS,
    LobbySettings,
)
from ui_screens import draw_color_swatch, draw_panel, draw_text_input


def copy_text_to_clipboard(text: str) -> tuple[bool, str]:
    """Copy plain text to Windows clipboard using tkinter."""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
        return True, f"Copied '{text}' to clipboard!"
    except Exception as exc:
        return False, f"Copy failed: {exc}"


class HostConfigUI:
    """Tabbed configuration menu for LAN Host and Local Host."""

    TABS = ["Basic", "Gameplay", "Perf", "Match", "Bots/Keys"]

    def __init__(self, settings: LobbySettings, is_local_mode: bool) -> None:
        self.settings = settings
        self.is_local_mode = is_local_mode
        self.tab_idx = 0
        self.hitboxes: list[tuple[pygame.Rect, callable]] = []
        self.awaiting_key_for_player: int | None = None

        self.btn_create = Button(WIDTH // 2 + 20, 610, 210, 56, "CREATE", (65, 183, 91))
        self.btn_back = Button(WIDTH // 2 - 230, 610, 210, 56, "BACK", (80, 148, 209))

    def _add_row(
        self,
        surface: pygame.Surface,
        fonts: dict[str, pygame.font.Font],
        mouse_pos: tuple[int, int],
        y: int,
        label: str,
        value_str: str,
        on_prev,
        on_next,
        enabled: bool = True,
    ) -> None:
        lbl_col = BLACK if enabled else (150, 165, 178)
        lbl_surf = fonts["small_bold"].render(label, True, lbl_col)
        surface.blit(lbl_surf, (230, y + 8))

        prev_rect = pygame.Rect(680, y, 44, 38)
        val_rect = pygame.Rect(732, y, 240, 38)
        next_rect = pygame.Rect(980, y, 44, 38)

        for r, sym, cb in ((prev_rect, "<", on_prev), (next_rect, ">", on_next)):
            col = (80, 148, 209) if enabled else (175, 190, 205)
            if enabled and r.collidepoint(mouse_pos):
                col = tuple(min(255, c + 22) for c in col)
            pygame.draw.rect(surface, col, r, border_radius=9)
            t = fonts["small_bold"].render(sym, True, WHITE)
            surface.blit(t, t.get_rect(center=r.center))
            if enabled:
                self.hitboxes.append((r, cb))

        pygame.draw.rect(surface, WHITE, val_rect, border_radius=9)
        pygame.draw.rect(surface, (180, 205, 225), val_rect, 2, border_radius=9)
        vt = fonts["small_bold"].render(value_str, True, lbl_col)
        surface.blit(vt, vt.get_rect(center=val_rect.center))

    def draw(
        self,
        surface: pygame.Surface,
        env: EnvironmentRenderer,
        fonts: dict[str, pygame.font.Font],
        mouse_pos: tuple[int, int],
        dt: float,
    ) -> None:
        self.hitboxes = []
        env.draw_environment(surface, dt)
        panel = pygame.Rect(160, 45, WIDTH - 320, 640)
        draw_panel(surface, panel, 26)

        mode_name = "LOCAL HOST CONFIG" if self.is_local_mode else "LAN HOST CONFIG"
        title = fonts["medium"].render(mode_name, True, (55, 125, 172))
        surface.blit(title, title.get_rect(center=(WIDTH // 2, 84)))

        # Tabs
        tab_w = 176
        start_x = (WIDTH - len(self.TABS) * (tab_w + 8)) // 2
        for idx, name in enumerate(self.TABS):
            r = pygame.Rect(start_x + idx * (tab_w + 8), 114, tab_w, 38)
            active = idx == self.tab_idx
            col = (55, 125, 172) if active else (130, 165, 190)
            if not active and r.collidepoint(mouse_pos):
                col = (95, 145, 180)
            pygame.draw.rect(surface, col, r, border_radius=10)
            t = fonts["small_bold"].render(name, True, WHITE)
            surface.blit(t, t.get_rect(center=r.center))
            self.hitboxes.append((r, lambda i=idx: setattr(self, "tab_idx", i)))

        s = self.settings
        s.clamp()
        y0 = 175
        step = 52

        if self.tab_idx == 0:  # Basic
            self._add_row(
                surface, fonts, mouse_pos, y0,
                "Players (1-8)", str(s.max_players),
                lambda: setattr(s, "max_players", max(1, s.max_players - 1)),
                lambda: setattr(s, "max_players", min(8, s.max_players + 1)),
            )
            lives_str = "INF" if s.lives is None else str(s.lives)
            self._add_row(
                surface, fonts, mouse_pos, y0 + step,
                "Lives (1-INF)", lives_str,
                lambda: setattr(s, "lives", 10 if s.lives is None else (None if s.lives <= 1 else s.lives - 1)),
                lambda: setattr(s, "lives", 1 if s.lives is None else (None if s.lives >= 10 else s.lives + 1)),
            )
            sc_str = "INF" if s.score_limit is None else str(s.score_limit)
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 2,
                "Score Limit (10-150 / INF)", sc_str,
                lambda: setattr(s, "score_limit", 150 if s.score_limit is None else (None if s.score_limit <= 10 else s.score_limit - 10)),
                lambda: setattr(s, "score_limit", 10 if s.score_limit is None else (None if s.score_limit >= 150 else s.score_limit + 10)),
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 3,
                "Private Lobby", "Yes" if s.private_lobby else "No",
                lambda: setattr(s, "private_lobby", not s.private_lobby),
                lambda: setattr(s, "private_lobby", not s.private_lobby),
                enabled=not self.is_local_mode,
            )
            mins = s.timer_seconds // 60
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 4,
                "Timer (M:S:MS)", f"{mins}:00:000",
                lambda: setattr(s, "timer_seconds", max(60, s.timer_seconds - 60)),
                lambda: setattr(s, "timer_seconds", min(3600, s.timer_seconds + 60)),
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 5,
                "Start Countdown", f"{s.start_countdown}s",
                lambda: setattr(s, "start_countdown", max(3, s.start_countdown - 1)),
                lambda: setattr(s, "start_countdown", min(20, s.start_countdown + 1)),
            )
            max_bots = max(0, min(7, s.max_players - 1))
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 6,
                "Bots (No / 1-7)", "No" if s.bots_count == 0 else str(s.bots_count),
                lambda: setattr(s, "bots_count", max(0, s.bots_count - 1)),
                lambda mb=max_bots: setattr(s, "bots_count", min(mb, s.bots_count + 1)),
            )

        elif self.tab_idx == 1:  # Gameplay
            self._add_row(
                surface, fonts, mouse_pos, y0,
                "Game Speed", f"{s.game_speed:.2f}x",
                lambda: setattr(s, "game_speed", round(max(0.5, s.game_speed - 0.25), 2)),
                lambda: setattr(s, "game_speed", round(min(3.0, s.game_speed + 0.25), 2)),
            )
            modes = ["Slow", "Normal", "Fast", "Custom"]
            self._add_row(
                surface, fonts, mouse_pos, y0 + step,
                "Pipe Speed", s.pipe_speed_mode,
                lambda m=modes: setattr(s, "pipe_speed_mode", m[(m.index(s.pipe_speed_mode) - 1) % len(m)]),
                lambda m=modes: setattr(s, "pipe_speed_mode", m[(m.index(s.pipe_speed_mode) + 1) % len(m)]),
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 2,
                "Custom Pipe Speed", f"{int(s.custom_pipe_speed)}",
                lambda: setattr(s, "custom_pipe_speed", max(100.0, s.custom_pipe_speed - 20.0)),
                lambda: setattr(s, "custom_pipe_speed", min(700.0, s.custom_pipe_speed + 20.0)),
                enabled=(s.pipe_speed_mode == "Custom"),
            )
            gaps = ["Very Easy", "Easy", "Normal", "Hard", "Extreme"]
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 3,
                "Pipe Gap", s.pipe_gap_mode,
                lambda g=gaps: setattr(s, "pipe_gap_mode", g[(g.index(s.pipe_gap_mode) - 1) % len(g)]),
                lambda g=gaps: setattr(s, "pipe_gap_mode", g[(g.index(s.pipe_gap_mode) + 1) % len(g)]),
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 4,
                "Gravity", f"{s.gravity_scale:.2f}x",
                lambda: setattr(s, "gravity_scale", round(max(0.5, s.gravity_scale - 0.25), 2)),
                lambda: setattr(s, "gravity_scale", round(min(2.0, s.gravity_scale + 0.25), 2)),
            )

        elif self.tab_idx == 2:  # Perf
            self._add_row(
                surface, fonts, mouse_pos, y0,
                "Show FPS", "Yes" if s.show_fps else "No",
                lambda: setattr(s, "show_fps", not s.show_fps),
                lambda: setattr(s, "show_fps", not s.show_fps),
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step,
                "Show Ping", "Yes" if s.show_ping else "No",
                lambda: setattr(s, "show_ping", not s.show_ping),
                lambda: setattr(s, "show_ping", not s.show_ping),
            )
            fps_str = "Unlimited" if s.fps_limit == 0 else str(s.fps_limit)
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 2,
                "FPS Limit", fps_str,
                lambda: setattr(s, "fps_limit", FPS_LIMIT_OPTIONS[(FPS_LIMIT_OPTIONS.index(s.fps_limit) - 1) % len(FPS_LIMIT_OPTIONS)]),
                lambda: setattr(s, "fps_limit", FPS_LIMIT_OPTIONS[(FPS_LIMIT_OPTIONS.index(s.fps_limit) + 1) % len(FPS_LIMIT_OPTIONS)]),
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 3,
                "VSync", "Yes" if s.vsync else "No",
                lambda: setattr(s, "vsync", not s.vsync),
                lambda: setattr(s, "vsync", not s.vsync),
            )

        elif self.tab_idx == 3:  # Match & Net
            self._add_row(
                surface, fonts, mouse_pos, y0,
                "Win Condition", s.win_condition,
                lambda: setattr(s, "win_condition", WIN_CONDITIONS[(WIN_CONDITIONS.index(s.win_condition) - 1) % len(WIN_CONDITIONS)]),
                lambda: setattr(s, "win_condition", WIN_CONDITIONS[(WIN_CONDITIONS.index(s.win_condition) + 1) % len(WIN_CONDITIONS)]),
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step,
                "Minimum Finishers", str(s.minimum_finishers),
                lambda: setattr(s, "minimum_finishers", max(1, s.minimum_finishers - 1)),
                lambda: setattr(s, "minimum_finishers", min(8, s.minimum_finishers + 1)),
                enabled=(s.win_condition == "First to Finish"),
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 2,
                "Rematch Voting", "Yes" if s.rematch_voting else "No",
                lambda: setattr(s, "rematch_voting", not s.rematch_voting),
                lambda: setattr(s, "rematch_voting", not s.rematch_voting),
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 3,
                "Tie Resolution", s.tie_resolution,
                lambda: None,
                lambda: None,
                enabled=False,
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 4,
                "Auto Reconnect", "Yes" if s.auto_reconnect else "No",
                lambda: setattr(s, "auto_reconnect", not s.auto_reconnect),
                lambda: setattr(s, "auto_reconnect", not s.auto_reconnect),
                enabled=not self.is_local_mode,
            )
            self._add_row(
                surface, fonts, mouse_pos, y0 + step * 5,
                "Allow Joining Mid-Game", "Yes" if s.allow_joining_mid_game else "No",
                lambda: setattr(s, "allow_joining_mid_game", not s.allow_joining_mid_game),
                lambda: setattr(s, "allow_joining_mid_game", not s.allow_joining_mid_game),
                enabled=not self.is_local_mode,
            )

        elif self.tab_idx == 4:  # Bots & Local Keys
            if s.bots_count == 0 and not self.is_local_mode:
                t = fonts["small"].render("No bots enabled (increase Bots in Basic tab).", True, (105, 145, 164))
                surface.blit(t, t.get_rect(center=(WIDTH // 2, 260)))
            for b_idx in range(s.bots_count):
                diff = s.bot_difficulties[b_idx]
                self._add_row(
                    surface, fonts, mouse_pos, y0 + b_idx * 46,
                    f"Bot {b_idx + 1} Difficulty", diff,
                    lambda i=b_idx: s.bot_difficulties.__setitem__(i, BOT_DIFFICULTIES[(BOT_DIFFICULTIES.index(s.bot_difficulties[i]) - 1) % len(BOT_DIFFICULTIES)]),
                    lambda i=b_idx: s.bot_difficulties.__setitem__(i, BOT_DIFFICULTIES[(BOT_DIFFICULTIES.index(s.bot_difficulties[i]) + 1) % len(BOT_DIFFICULTIES)]),
                )
            if self.is_local_mode:
                human_slots = max(1, s.max_players - s.bots_count)
                start_ky = y0 + s.bots_count * 46 + 10
                hdr = fonts["small_bold"].render("Local Player Keys (Click to rebind):", True, (55, 125, 172))
                surface.blit(hdr, (230, start_ky))
                for p_idx in range(min(human_slots, 8)):
                    col_x = 230 + (p_idx % 2) * 410
                    row_y = start_ky + 32 + (p_idx // 2) * 38
                    key_name = "..." if self.awaiting_key_for_player == p_idx else pygame.key.name(s.local_keys[p_idx]).upper()
                    r = pygame.Rect(col_x, row_y, 380, 32)
                    pygame.draw.rect(surface, WHITE, r, border_radius=8)
                    pygame.draw.rect(surface, (80, 148, 209), r, 2, border_radius=8)
                    kt = fonts["tiny_bold"].render(f"Player {p_idx + 1}: [{key_name}]", True, BLACK)
                    surface.blit(kt, (r.x + 12, r.y + 6))
                    self.hitboxes.append((r, lambda pi=p_idx: setattr(self, "awaiting_key_for_player", pi)))

        self.btn_back.draw(surface, mouse_pos, fonts["medium"])
        self.btn_create.draw(surface, mouse_pos, fonts["medium"])

    def handle_click(self, pos: tuple[int, int]) -> str | None:
        if self.btn_back.clicked(pos):
            return "BACK"
        if self.btn_create.clicked(pos):
            return "CREATE"
        for rect, cb in self.hitboxes:
            if rect.collidepoint(pos):
                cb()
                return None
        return None

    def handle_key(self, key: int) -> None:
        if self.awaiting_key_for_player is not None:
            self.settings.local_keys[self.awaiting_key_for_player] = key
            self.awaiting_key_for_player = None


def draw_join_screen(
    surface: pygame.Surface,
    env: EnvironmentRenderer,
    fonts: dict[str, pygame.font.Font],
    mouse_pos: tuple[int, int],
    dt: float,
    player_name: str,
    lobby_code: str,
    active_field: str,
    error_msg: str,
    waiting_approval: bool,
    color_choices: list[str] | None,
    buttons: dict[str, Button],
    color_buttons: list[tuple[pygame.Rect, str]],
) -> tuple[pygame.Rect, pygame.Rect]:
    env.draw_environment(surface, dt)
    panel = pygame.Rect(WIDTH // 2 - 280, 105, 560, 505)
    draw_panel(surface, panel, 28)

    title = fonts["large"].render("JOIN GAME", True, (55, 125, 172))
    surface.blit(title, title.get_rect(center=(WIDTH // 2, 165)))

    name_rect = pygame.Rect(WIDTH // 2 - 200, 230, 400, 48)
    code_rect = pygame.Rect(WIDTH // 2 - 200, 315, 400, 48)

    lbl1 = fonts["tiny_bold"].render("PLAYER NAME", True, (85, 125, 150))
    surface.blit(lbl1, (name_rect.x, name_rect.y - 22))
    draw_text_input(surface, name_rect, player_name, "Enter your name...", active_field == "name", fonts["small"])

    lbl2 = fonts["tiny_bold"].render("LOBBY CODE (6 CHARS)", True, (85, 125, 150))
    surface.blit(lbl2, (code_rect.x, code_rect.y - 22))
    draw_text_input(surface, code_rect, lobby_code, "e.g. A7K2PX", active_field == "code", fonts["small"])

    if color_choices:
        lbl3 = fonts["small_bold"].render("CHOOSE YOUR COLOR:", True, (55, 125, 172))
        surface.blit(lbl3, lbl3.get_rect(center=(WIDTH // 2, 392)))
        color_buttons.clear()
        start_x = WIDTH // 2 - (len(color_choices) * 130) // 2
        for idx, cname in enumerate(color_choices):
            r = pygame.Rect(start_x + idx * 130 + 5, 412, 120, 48)
            col = PLAYER_COLOR_PALETTE[cname][0]
            pygame.draw.rect(surface, col, r, border_radius=12)
            pygame.draw.rect(surface, WHITE, r, 3, border_radius=12)
            t = fonts["small_bold"].render(cname, True, WHITE)
            surface.blit(t, t.get_rect(center=r.center))
            color_buttons.append((r, cname))
    elif waiting_approval:
        wait_t = fonts["small_bold"].render("Waiting for host approval...", True, (55, 125, 172))
        surface.blit(wait_t, wait_t.get_rect(center=(WIDTH // 2, 425)))
    else:
        buttons["join_submit"].draw(surface, mouse_pos, fonts["medium"])

    buttons["join_back"].draw(surface, mouse_pos, fonts["medium"])

    if error_msg:
        err = fonts["tiny_bold"].render(error_msg, True, (220, 70, 65))
        surface.blit(err, err.get_rect(center=(WIDTH // 2, panel.bottom - 20)))

    return name_rect, code_rect


def draw_lobby_screen(
    surface: pygame.Surface,
    env: EnvironmentRenderer,
    fonts: dict[str, pygame.font.Font],
    mouse_pos: tuple[int, int],
    dt: float,
    lobby_code: str,
    is_host: bool,
    is_local_mode: bool,
    players: list[PlayerState],
    pending_requests: list[dict],
    buttons: dict[str, Button],
    action_hitboxes: list[tuple[pygame.Rect, str, str]],
    status_msg: str = "",
) -> None:
    action_hitboxes.clear()
    env.draw_environment(surface, dt)
    panel = pygame.Rect(140, 45, WIDTH - 280, 635)
    draw_panel(surface, panel, 28)

    hdr_text = "LOCAL LOBBY" if is_local_mode else f"LOBBY CODE: {lobby_code}"
    hdr = fonts["large"].render(hdr_text, True, (55, 125, 172))
    surface.blit(hdr, (panel.x + 36, panel.y + 24))

    if not is_local_mode:
        buttons["lobby_copy"].draw(surface, mouse_pos, fonts["small_bold"])

    # Player list
    y = panel.y + 100
    for p in players:
        row = pygame.Rect(panel.x + 36, y, panel.width - 72, 44)
        pygame.draw.rect(surface, WHITE, row, border_radius=10)
        pygame.draw.rect(surface, (185, 210, 228), row, 2, border_radius=10)
        draw_color_swatch(surface, (row.x + 24, row.centery), p.color, 10)

        badges = []
        if p.is_host:
            badges.append("HOST")
        if p.is_trusted:
            badges.append("TRUSTED")
        if p.is_bot:
            badges.append(f"BOT:{p.bot_difficulty}")
        if not p.connected:
            badges.append("RECONNECTING")

        badge_str = f"  [{' | '.join(badges)}]" if badges else ""
        txt = fonts["small_bold"].render(f"{p.name} ({p.color}){badge_str}", True, BLACK)
        surface.blit(txt, (row.x + 44, row.y + 10))

        if is_host and not p.is_host and not p.is_bot and not is_local_mode:
            kick_r = pygame.Rect(row.right - 85, row.y + 6, 74, 32)
            pygame.draw.rect(surface, (220, 85, 80), kick_r, border_radius=8)
            kt = fonts["tiny_bold"].render("KICK", True, WHITE)
            surface.blit(kt, kt.get_rect(center=kick_r.center))
            action_hitboxes.append((kick_r, "KICK", p.player_id))

            trust_r = pygame.Rect(row.right - 185, row.y + 6, 92, 32)
            tcol = (65, 175, 95) if p.is_trusted else (80, 148, 209)
            pygame.draw.rect(surface, tcol, trust_r, border_radius=8)
            tt = fonts["tiny_bold"].render("TRUSTED" if p.is_trusted else "TRUST", True, WHITE)
            surface.blit(tt, tt.get_rect(center=trust_r.center))
            action_hitboxes.append((trust_r, "TRUST", p.player_id))

        y += 50

    # Pending private lobby requests (host only)
    if is_host and pending_requests:
        req = pending_requests[0]
        req_box = pygame.Rect(panel.x + 36, panel.bottom - 140, panel.width - 72, 48)
        pygame.draw.rect(surface, (255, 245, 215), req_box, border_radius=10)
        pygame.draw.rect(surface, (235, 175, 65), req_box, 2, border_radius=10)
        rt = fonts["small_bold"].render(f"Join request: {req['name']}", True, BLACK)
        surface.blit(rt, (req_box.x + 14, req_box.y + 12))

        acc_r = pygame.Rect(req_box.right - 190, req_box.y + 7, 86, 34)
        rej_r = pygame.Rect(req_box.right - 96, req_box.y + 7, 86, 34)
        pygame.draw.rect(surface, (65, 183, 91), acc_r, border_radius=8)
        pygame.draw.rect(surface, (220, 85, 80), rej_r, border_radius=8)
        surface.blit(fonts["tiny_bold"].render("ACCEPT", True, WHITE), fonts["tiny_bold"].render("ACCEPT", True, WHITE).get_rect(center=acc_r.center))
        surface.blit(fonts["tiny_bold"].render("REJECT", True, WHITE), fonts["tiny_bold"].render("REJECT", True, WHITE).get_rect(center=rej_r.center))
        action_hitboxes.append((acc_r, "ACCEPT", req["conn_id"]))
        action_hitboxes.append((rej_r, "REJECT", req["conn_id"]))

    if is_host:
        buttons["lobby_start"].draw(surface, mouse_pos, fonts["medium"])
        buttons["lobby_stop"].draw(surface, mouse_pos, fonts["medium"])
    else:
        wt = fonts["small_bold"].render("Waiting for host to start...", True, (85, 125, 150))
        surface.blit(wt, wt.get_rect(center=(WIDTH // 2, panel.bottom - 52)))

    buttons["lobby_leave"].draw(surface, mouse_pos, fonts["small_bold"])

    if status_msg:
        st = fonts["tiny_bold"].render(status_msg, True, (55, 125, 172))
        surface.blit(st, st.get_rect(center=(WIDTH // 2, panel.bottom - 18)))
