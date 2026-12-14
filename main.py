"""Flappy Bird - Singleplayer, Local Multiplayer, and LAN Multiplayer."""

from __future__ import annotations

import math
import os
import random
import sys
import time
import uuid
import pygame

from assets import (
    Button,
    EnvironmentRenderer,
    blur_surface,
    copy_surface_to_clipboard,
    draw_bird,
    draw_pipes,
    init_fonts,
)
from game_core import (
    MatchController,
    PlayerState,
    pipe_gap_for_index,
    rank_players,
    step_player_simulation,
)
from lobby_ui import (
    HostConfigUI,
    copy_text_to_clipboard,
    draw_join_screen,
    draw_lobby_screen,
)
from network import (
    LanClient,
    LanHostServer,
    discover_lobby,
    generate_lobby_code,
    pick_new_host,
    pick_three_available_colors,
    validate_join_request,
)
from settings import (
    BASE_GRAVITY,
    BASE_PIPE_GAP,
    BASE_PIPE_INTERVAL,
    BASE_PIPE_SPEED,
    BOT_NAMES,
    FLAP_STRENGTH,
    GROUND_Y,
    HEIGHT,
    HOST_COLOR_NAME,
    PIPE_WIDTH,
    WHITE,
    WIDTH,
    LobbySettings,
    validate_player_name,
)
from ui_screens import (
    draw_lives_hud,
    draw_local_multiplayer_view,
    draw_main_menu,
    draw_multiplayer_menu,
    draw_multiplayer_results,
    draw_pause_overlay,
    draw_perf_hud,
    draw_position_bar,
    draw_singleplayer_death,
    draw_sudden_death_view,
)


def main() -> None:
    pygame.init()

    is_android = "ANDROID_ARGUMENT" in os.environ
    settings = LobbySettings()
    vsync_enabled = False
    if is_android:
        try:
            display_surface = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        except pygame.error:
            display_surface = pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN)
    else:
        display_surface = pygame.display.set_mode(
            (WIDTH, HEIGHT), pygame.DOUBLEBUF | pygame.RESIZABLE, vsync=0
        )
    screen = pygame.Surface((WIDTH, HEIGHT)).convert()
    pygame.display.set_caption("Flappy Bird")
    pygame.mouse.set_visible(not is_android)
    clock = pygame.time.Clock()
    fonts = init_fonts()
    env = EnvironmentRenderer()

    scaled_frame: pygame.Surface | None = None
    scaled_frame_size: tuple[int, int] | None = None

    def apply_display_mode(w: int, h: int, vsync: bool) -> None:
        nonlocal display_surface, vsync_enabled
        vsync_enabled = vsync
        try:
            display_surface = pygame.display.set_mode(
                (w, h), pygame.DOUBLEBUF | pygame.RESIZABLE, vsync=1 if vsync else 0
            )
        except pygame.error:
            display_surface = pygame.display.set_mode(
                (w, h), pygame.DOUBLEBUF | pygame.RESIZABLE
            )

    def get_viewport() -> tuple[int, int, int, int, float]:
        dw, dh = display_surface.get_size()
        scale = min(dw / WIDTH, dh / HEIGHT)
        vw = max(1, round(WIDTH * scale))
        vh = max(1, round(HEIGHT * scale))
        vx = (dw - vw) // 2
        vy = (dh - vh) // 2
        return vx, vy, vw, vh, scale

    def screen_to_game(pos: tuple[int, int]) -> tuple[int, int]:
        vx, vy, _, _, scale = get_viewport()
        return int((pos[0] - vx) / scale), int((pos[1] - vy) / scale)

    def present_frame() -> None:
        nonlocal scaled_frame, scaled_frame_size
        vx, vy, vw, vh, _ = get_viewport()
        target_size = (vw, vh)
        if scaled_frame is None or scaled_frame_size != target_size:
            scaled_frame = pygame.Surface(target_size).convert()
            scaled_frame_size = target_size
        pygame.transform.smoothscale(screen, target_size, scaled_frame)
        display_surface.fill((20, 35, 50))
        display_surface.blit(scaled_frame, (vx, vy))
        pygame.display.flip()

    # ============================================================
    # BUTTONS
    # ============================================================
    buttons = {
        # Main menu (exactly Singleplayer, Multiplayer, Exit)
        "singleplayer": Button(WIDTH // 2 - 140, 345, 280, 68, "Singleplayer", (65, 183, 91)),
        "multiplayer": Button(WIDTH // 2 - 140, 428, 280, 68, "Multiplayer", (80, 148, 209)),
        "exit": Button(WIDTH // 2 - 140, 511, 280, 68, "Exit", (220, 91, 83)),
        # Multiplayer menu
        "lan_host": Button(WIDTH // 2 - 140, 230, 280, 66, "LAN Host", (65, 183, 91)),
        "local_host": Button(WIDTH // 2 - 140, 312, 280, 66, "Local Host", (80, 148, 209)),
        "join_game": Button(WIDTH // 2 - 140, 394, 280, 66, "Join Game", (235, 165, 55)),
        "mp_back": Button(WIDTH // 2 - 140, 488, 280, 62, "Main Menu", (120, 140, 160)),
        # Singleplayer death (3 square buttons: Retry, Home, Share)
        "sp_retry": Button(WIDTH // 2 - 185, 435, 110, 110, "Retry", (65, 183, 91)),
        "sp_home": Button(WIDTH // 2 - 55, 435, 110, 110, "Home", (80, 148, 209)),
        "sp_share": Button(WIDTH // 2 + 75, 435, 110, 110, "Share", (235, 165, 55)),
        # Pause overlay
        "pause_resume": Button(WIDTH // 2 - 130, HEIGHT // 2 - 40, 260, 58, "Resume", (65, 183, 91)),
        "pause_stop": Button(WIDTH // 2 - 130, HEIGHT // 2 + 30, 260, 58, "Stop Game", (235, 165, 55)),
        "pause_exit": Button(WIDTH // 2 - 130, HEIGHT // 2 + 100, 260, 58, "Exit", (220, 91, 83)),
        # Join screen
        "join_submit": Button(WIDTH // 2 + 15, 515, 190, 56, "Join", (65, 183, 91)),
        "join_back": Button(WIDTH // 2 - 205, 515, 190, 56, "Main Menu", (80, 148, 209)),
        # Lobby screen
        "lobby_copy": Button(WIDTH - 340, 68, 150, 44, "Copy", (80, 148, 209)),
        "lobby_start": Button(WIDTH // 2 - 220, 608, 170, 54, "▷ Start", (65, 183, 91)),
        "lobby_stop": Button(WIDTH // 2 - 30, 608, 150, 54, "● Stop", (220, 91, 83)),
        "lobby_leave": Button(WIDTH // 2 + 140, 608, 150, 54, "Leave", (120, 140, 160)),
        # Results screen
        "res_rematch": Button(WIDTH // 2 - 245, 500, 150, 64, "Rematch", (65, 183, 91)),
        "res_share": Button(WIDTH // 2 - 75, 500, 150, 64, "Share", (235, 165, 55)),
        "res_leave": Button(WIDTH // 2 + 95, 500, 150, 64, "Leave", (80, 148, 209)),
        "res_vote_no": Button(WIDTH // 2 - 245, 572, 150, 34, "Vote No", (220, 91, 83)),
    }

    # ============================================================
    # GAME STATE
    # ============================================================
    state = "MAIN_MENU"
    menu_time = 0.0
    ground_offset = 0.0
    blurred_bg: pygame.Surface | None = None
    status_toast = ""
    status_toast_until = 0.0

    def set_toast(msg: str, duration: float = 3.0) -> None:
        nonlocal status_toast, status_toast_until
        status_toast = msg
        status_toast_until = time.perf_counter() + duration

    # Singleplayer state (preserved original)
    sp_score = 0
    sp_best = 0
    sp_bird_x = 310.0
    sp_bird_y = 320.0
    sp_bird_vel = 0.0
    sp_pipes: list[dict] = []
    sp_pipe_timer = 0.0
    sp_countdown = 3.0
    sp_resume_countdown = 0.0
    sp_results_rect: pygame.Rect | None = None

    def sp_start() -> None:
        nonlocal state, sp_score, sp_bird_y, sp_bird_vel, sp_pipes, sp_pipe_timer, ground_offset, sp_countdown, sp_resume_countdown
        sp_score = 0
        sp_bird_y = 320.0
        sp_bird_vel = 0.0
        sp_pipes = []
        sp_pipe_timer = 0.0
        ground_offset = 0.0
        sp_countdown = 3.0
        sp_resume_countdown = 0.0
        state = "SP_COUNTDOWN"

    def sp_check_collision() -> bool:
        bird_rect = pygame.Rect(round(sp_bird_x - 20), round(sp_bird_y - 15), 41, 31)
        if bird_rect.bottom >= GROUND_Y or bird_rect.top <= 0:
            return True
        for pipe in sp_pipes:
            x = round(pipe["x"])
            gap_y = pipe["gap_y"]
            top_r = pygame.Rect(x - 5, 0, PIPE_WIDTH + 10, gap_y - BASE_PIPE_GAP // 2)
            bot_r = pygame.Rect(x - 5, gap_y + BASE_PIPE_GAP // 2, PIPE_WIDTH + 10, GROUND_Y)
            if bird_rect.colliderect(top_r) or bird_rect.colliderect(bot_r):
                return True
        return False

    # Multiplayer state
    host_config_ui: HostConfigUI | None = None
    is_local_mode = False
    is_host = False
    lobby_code = ""
    local_player_id = "host"
    players: list[PlayerState] = []
    match_ctrl: MatchController | None = None
    mp_countdown = 3.0
    mp_pause_saved_state = "MP_PLAYING"
    rematch_votes: dict[str, bool] = {}
    mp_results_rect: pygame.Rect | None = None

    # LAN networking
    lan_server: LanHostServer | None = None
    lan_client: LanClient | None = None
    pending_requests: list[dict] = []  # {"conn_id", "name", "reconnect_token"}
    last_state_broadcast = 0.0
    reconnect_attempt_at = 0.0

    # Client-side mirrored state
    client_pipe_seed = 1
    client_round_elapsed = 0.0
    client_local_pipes: list[dict] = []
    client_local_pipe_timer = 0.0
    client_local_pipe_index = 0
    client_local_ground = 0.0

    # Join screen inputs
    join_name = "Player"
    join_code = ""
    join_active_field = "name"
    join_error = ""
    join_waiting_approval = False
    join_color_choices: list[str] | None = None
    join_color_buttons: list[tuple[pygame.Rect, str]] = []
    lobby_action_hitboxes: list[tuple[pygame.Rect, str, str]] = []

    def cleanup_network() -> None:
        nonlocal lan_server, lan_client
        if lan_server is not None:
            lan_server.stop()
            lan_server = None
        if lan_client is not None:
            lan_client.disconnect()
            lan_client = None

    def create_bots_for_lobby() -> None:
        available_names = list(BOT_NAMES)
        random.shuffle(available_names)
        used_colors = {p.color for p in players}
        from settings import JOIN_COLOR_NAMES

        avail_colors = [c for c in JOIN_COLOR_NAMES if c not in used_colors]
        for i in range(settings.bots_count):
            b_name = available_names[i % len(available_names)]
            b_col = avail_colors[i % len(avail_colors)] if avail_colors else "Blue"
            players.append(
                PlayerState(
                    player_id=f"bot-{i}-{uuid.uuid4().hex[:4]}",
                    name=b_name,
                    color=b_col,
                    is_bot=True,
                    bot_difficulty=settings.bot_difficulties[i],
                )
            )

    def start_host_lobby(local_mode: bool) -> None:
        nonlocal state, is_local_mode, is_host, lobby_code, players, local_player_id, lan_server, pending_requests
        cleanup_network()
        is_local_mode = local_mode
        is_host = True
        pending_requests = []
        players = []
        settings.clamp()

        if settings.vsync != vsync_enabled:
            apply_display_mode(*display_surface.get_size(), settings.vsync)

        if local_mode:
            lobby_code = "LOCAL"
            human_count = max(1, settings.max_players - settings.bots_count)
            from settings import JOIN_COLOR_NAMES

            for i in range(human_count):
                col = HOST_COLOR_NAME if i == 0 else JOIN_COLOR_NAMES[(i - 1) % len(JOIN_COLOR_NAMES)]
                players.append(
                    PlayerState(
                        player_id=f"local-{i}",
                        name=f"Player {i + 1}",
                        color=col,
                        is_host=(i == 0),
                        local_index=i,
                    )
                )
            local_player_id = "local-0"
            create_bots_for_lobby()
        else:
            lobby_code = generate_lobby_code()
            local_player_id = f"host-{uuid.uuid4().hex[:6]}"
            players.append(
                PlayerState(
                    player_id=local_player_id,
                    name="Host",
                    color=HOST_COLOR_NAME,
                    is_host=True,
                )
            )
            create_bots_for_lobby()
            lan_server = LanHostServer(lobby_code, settings)
            lan_server.start()

        state = "LOBBY"

    def begin_mp_round() -> None:
        nonlocal state, match_ctrl, mp_countdown, rematch_votes
        rematch_votes = {}
        match_ctrl = MatchController(settings, players)
        match_ctrl.start_round()
        mp_countdown = float(settings.start_countdown)
        state = "MP_COUNTDOWN"
        if lan_server is not None:
            broadcast_lan_state()

    def broadcast_lan_state() -> None:
        if lan_server is None:
            return
        payload = {
            "type": "STATE",
            "state": state,
            "lobby_code": lobby_code,
            "settings": settings.to_dict(),
            "countdown": round(mp_countdown, 2),
            "pipe_seed": match_ctrl.pipe_seed if match_ctrl else 1,
            "elapsed": round(match_ctrl.round_elapsed, 3) if match_ctrl else 0.0,
            "players": [p.to_summary_dict() for p in players],
            "rematch_votes": rematch_votes,
            "sudden_death": (
                {
                    "duelists": [
                        match_ctrl.sudden_death.duel_players[0].player_id,
                        match_ctrl.sudden_death.duel_players[1].player_id,
                    ],
                    "countdown": round(match_ctrl.sudden_death.duel_countdown, 2),
                    "pipe_seed": match_ctrl.sudden_death.pipe_seed,
                }
                if match_ctrl and match_ctrl.sudden_death and match_ctrl.sudden_death.duel_players
                else None
            ),
        }
        lan_server.broadcast(payload)

    def perform_host_migration_as_host(reason: str = "Host left") -> None:
        """Old host voluntarily hands off authority to Trusted Player or random human."""
        if lan_server is None:
            return
        trusted = next((p.player_id for p in players if p.is_trusted and p.connected), None)
        new_host = pick_new_host(players, trusted)
        if new_host is not None:
            lan_server.broadcast(
                {
                    "type": "HOST_MIGRATE_ELECTED",
                    "new_host_id": new_host.player_id,
                    "reason": reason,
                }
            )
            time.sleep(0.08)
        cleanup_network()

    def process_lan_host_events() -> None:
        nonlocal state, match_ctrl
        if lan_server is None:
            return
        while not lan_server.incoming_events.empty():
            ev = lan_server.incoming_events.get()
            etype = ev.get("type")
            conn_id = ev.get("_conn_id", "")

            if etype == "JOIN_REQUEST":
                # Check reconnection first
                token = ev.get("reconnect_token", "")
                if settings.auto_reconnect and ev.get("is_reconnect") and token:
                    existing = next((p for p in players if p.player_id == token or getattr(p, "reconnect_token", "") == token), None)
                    if existing is not None:
                        existing.connected = True
                        lan_server.bind_player_to_conn(conn_id, existing.player_id)
                        lan_server.send_to_conn(
                            conn_id,
                            {
                                "type": "JOIN_ACCEPTED",
                                "player_id": existing.player_id,
                                "color": existing.color,
                                "join_penalty": existing.join_penalty,
                            },
                        )
                        broadcast_lan_state()
                        continue

                round_active = state in ("MP_COUNTDOWN", "MP_PLAYING", "MP_PAUSED", "MP_SUDDEN_DEATH")
                ok, cleaned_name, err = validate_join_request(ev, lobby_code, players, settings, round_active)
                if not ok:
                    lan_server.send_to_conn(conn_id, {"type": "JOIN_REJECTED", "reason": err})
                    continue

                if settings.private_lobby:
                    pending_requests.append(
                        {"conn_id": conn_id, "name": cleaned_name, "reconnect_token": token}
                    )
                    lan_server.send_to_conn(conn_id, {"type": "WAITING_APPROVAL"})
                else:
                    used = {p.color for p in players}
                    choices = pick_three_available_colors(used)
                    lan_server.send_to_conn(
                        conn_id,
                        {"type": "COLOR_CHOICES", "colors": choices, "name": cleaned_name, "reconnect_token": token},
                    )

            elif etype == "SELECT_COLOR":
                color = ev.get("color", "Blue")
                cleaned_name = ev.get("name", "Player")
                token = ev.get("reconnect_token", "")
                pid = token or f"p-{uuid.uuid4().hex[:6]}"
                round_active = state in ("MP_COUNTDOWN", "MP_PLAYING", "MP_PAUSED", "MP_SUDDEN_DEATH")
                penalty = 0
                if round_active and match_ctrl is not None:
                    penalty = -(int(match_ctrl.round_elapsed // 60) * 10)
                new_p = PlayerState(
                    player_id=pid,
                    name=cleaned_name,
                    color=color,
                    lives=settings.lives,
                    join_penalty=penalty,
                )
                players.append(new_p)
                lan_server.bind_player_to_conn(conn_id, pid)
                lan_server.send_to_conn(
                    conn_id,
                    {"type": "JOIN_ACCEPTED", "player_id": pid, "color": color, "join_penalty": penalty},
                )
                broadcast_lan_state()

            elif etype == "FLAP":
                pid = ev.get("player_id")
                p = next((x for x in players if x.player_id == pid), None)
                if p and not p.paused and p.pause_countdown <= 0:
                    p.bird_velocity = settings.effective_flap_strength()

            elif etype == "PAUSE":
                pid = ev.get("player_id")
                p = next((x for x in players if x.player_id == pid), None)
                if p:
                    p.paused = True

            elif etype == "RESUME":
                pid = ev.get("player_id")
                p = next((x for x in players if x.player_id == pid), None)
                if p:
                    p.paused = False
                    p.pause_countdown = 3.0

            elif etype == "REMATCH_VOTE":
                pid = ev.get("player_id")
                if pid:
                    rematch_votes[pid] = bool(ev.get("vote", True))
                    broadcast_lan_state()

            elif etype == "LEAVE":
                pid = ev.get("player_id")
                players[:] = [p for p in players if p.player_id != pid]
                broadcast_lan_state()

            elif etype == "DISCONNECTED":
                pid = ev.get("player_id")
                p = next((x for x in players if x.player_id == pid), None)
                if p:
                    if settings.auto_reconnect:
                        p.connected = False
                    else:
                        players.remove(p)
                    broadcast_lan_state()

    def process_lan_client_events() -> None:
        nonlocal state, join_waiting_approval, join_color_choices, join_error
        nonlocal local_player_id, lobby_code, is_host, players, mp_countdown
        nonlocal client_pipe_seed, client_round_elapsed, rematch_votes
        nonlocal lan_server, lan_client, reconnect_attempt_at

        if lan_client is None:
            return
        lan_client.tick_ping()

        while not lan_client.incoming_events.empty():
            ev = lan_client.incoming_events.get()
            etype = ev.get("type")

            if etype == "WAITING_APPROVAL":
                join_waiting_approval = True
                join_error = ""
            elif etype == "COLOR_CHOICES":
                join_waiting_approval = False
                join_color_choices = ev.get("colors", ["Blue", "Green", "Pink"])
                join_error = ""
            elif etype == "JOIN_REJECTED":
                join_waiting_approval = False
                join_color_choices = None
                join_error = ev.get("reason", "Join rejected.")
                lan_client.close_socket_only()
            elif etype == "JOIN_ACCEPTED":
                local_player_id = ev.get("player_id", local_player_id)
                pen = ev.get("join_penalty", 0)
                if pen < 0:
                    set_toast(f"Joined mid-game! Late penalty: {pen} pts", 4.0)
                join_waiting_approval = False
                join_color_choices = None
                state = "LOBBY"
            elif etype == "KICKED":
                set_toast(ev.get("reason", "Removed from lobby."), 4.0)
                cleanup_network()
                state = "MP_MENU"
            elif etype == "HOST_MIGRATE_ELECTED":
                new_host_id = ev.get("new_host_id")
                if new_host_id == local_player_id:
                    # Become the new authoritative host!
                    lan_client.close_socket_only()
                    lan_client = None
                    is_host = True
                    for p in players:
                        p.is_host = p.player_id == local_player_id
                        if p.is_host:
                            p.is_trusted = False
                    lan_server = LanHostServer(lobby_code, settings)
                    lan_server.start()
                    state = "LOBBY"
                    set_toast("You are now the Host!", 3.5)
                    return
                else:
                    # Wait briefly and rediscover new host
                    reconnect_attempt_at = time.perf_counter() + 0.6
                    set_toast("Host left. Migrating to new host...", 3.0)
            elif etype == "CONNECTION_LOST":
                if settings.auto_reconnect:
                    reconnect_attempt_at = time.perf_counter() + 1.0
                    set_toast("Connection lost. Reconnecting...", 3.0)
                else:
                    set_toast("Disconnected from host.", 3.5)
                    cleanup_network()
                    state = "MP_MENU"
            elif etype == "STATE":
                lobby_code = ev.get("lobby_code", lobby_code)
                if "settings" in ev:
                    loaded = LobbySettings.from_dict(ev["settings"])
                    for k, v in loaded.to_dict().items():
                        setattr(settings, k, v)
                mp_countdown = float(ev.get("countdown", 0.0))
                client_pipe_seed = int(ev.get("pipe_seed", 1))
                client_round_elapsed = float(ev.get("elapsed", 0.0))
                rematch_votes = dict(ev.get("rematch_votes", {}))

                new_players: list[PlayerState] = []
                for pd in ev.get("players", []):
                    ps = PlayerState(
                        player_id=pd["player_id"],
                        name=pd["name"],
                        color=pd["color"],
                        is_host=pd.get("is_host", False),
                        is_bot=pd.get("is_bot", False),
                        bot_difficulty=pd.get("bot_difficulty", "Pro"),
                        is_trusted=pd.get("is_trusted", False),
                        connected=pd.get("connected", True),
                        ping_ms=pd.get("ping_ms", 0),
                        bird_y=pd.get("bird_y", 320.0),
                        bird_velocity=pd.get("bird_velocity", 0.0),
                        lives=pd.get("lives"),
                        earned_score=pd.get("earned_score", 0),
                        join_penalty=pd.get("join_penalty", 0),
                        finished_rank=pd.get("finished_rank"),
                        eliminated=pd.get("eliminated", False),
                        paused=pd.get("paused", False),
                    )
                    new_players.append(ps)
                players = new_players

                remote_state = ev.get("state", "LOBBY")
                if state != "MP_PAUSED":
                    state = remote_state

    # ============================================================
    # MAIN LOOP
    # ============================================================
    running = True
    app_active = True

    while running:
        tick_limit = 60 if is_android else (settings.fps_limit if state.startswith("MP_") or state == "HOST_CONFIG" else 120)
        raw_dt = clock.tick(tick_limit) / 1000.0
        dt = min(raw_dt, 0.025) if app_active else 0.0
        current_fps = clock.get_fps()
        mouse_pos = screen_to_game(pygame.mouse.get_pos())

        if status_toast and time.perf_counter() > status_toast_until:
            status_toast = ""

        # Reconnection / host migration retry for clients
        if lan_client is not None and not lan_client.connected and reconnect_attempt_at > 0 and time.perf_counter() >= reconnect_attempt_at:
            reconnect_attempt_at = 0.0
            found = discover_lobby(lobby_code, timeout=1.0)
            if found:
                lan_client.host_ip, lan_client.tcp_port = found
            if not lan_client.attempt_reconnect():
                if settings.auto_reconnect:
                    reconnect_attempt_at = time.perf_counter() + 2.0

        # Network pumps
        if is_host and lan_server is not None:
            process_lan_host_events()
        elif not is_host and lan_client is not None:
            process_lan_client_events()

        # ---------------- EVENTS ----------------
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            lost_focus = {
                getattr(pygame, "WINDOWFOCUSLOST", -1001),
                getattr(pygame, "WINDOWMINIMIZED", -1002),
                getattr(pygame, "WINDOWHIDDEN", -1003),
            }
            gained_focus = {
                getattr(pygame, "WINDOWFOCUSGAINED", -1004),
                getattr(pygame, "WINDOWRESTORED", -1005),
                getattr(pygame, "WINDOWSHOWN", -1006),
            }
            if event.type in lost_focus:
                app_active = False
            elif event.type in gained_focus:
                app_active = True

            if event.type == pygame.VIDEORESIZE and not is_android:
                apply_display_mode(max(480, event.w), max(270, event.h), vsync_enabled)

            if event.type == pygame.KEYDOWN:
                if state == "HOST_CONFIG" and host_config_ui is not None and host_config_ui.awaiting_key_for_player is not None:
                    host_config_ui.handle_key(event.key)
                    continue

                if state == "JOIN_GAME" and not join_waiting_approval and not join_color_choices:
                    if event.key == pygame.K_TAB:
                        join_active_field = "code" if join_active_field == "name" else "name"
                    elif event.key == pygame.K_BACKSPACE:
                        if join_active_field == "name":
                            join_name = join_name[:-1]
                        else:
                            join_code = join_code[:-1]
                    elif event.key == pygame.K_RETURN:
                        pass
                    elif event.unicode and event.unicode.isprintable():
                        if join_active_field == "name" and len(join_name) < 16:
                            join_name += event.unicode
                        elif join_active_field == "code" and len(join_code) < 18:
                            join_code += event.unicode.upper()

                back_key = getattr(pygame, "K_AC_BACK", None)
                if event.key == pygame.K_ESCAPE or (back_key is not None and event.key == back_key):
                    if state == "SP_PLAYING":
                        blurred_bg = blur_surface(screen)
                        state = "SP_PAUSED"
                    elif state == "SP_PAUSED":
                        sp_resume_countdown = 3.0
                        state = "SP_PLAYING"
                    elif state in ("MP_PLAYING", "MP_SUDDEN_DEATH"):
                        blurred_bg = blur_surface(screen)
                        mp_pause_saved_state = state
                        me = next((p for p in players if p.player_id == local_player_id), None)
                        if me:
                            me.paused = True
                        if lan_client is not None:
                            lan_client.send({"type": "PAUSE", "player_id": local_player_id})
                        state = "MP_PAUSED"
                    elif state == "MP_PAUSED":
                        me = next((p for p in players if p.player_id == local_player_id), None)
                        if me:
                            me.paused = False
                            me.pause_countdown = 3.0
                        if lan_client is not None:
                            lan_client.send({"type": "RESUME", "player_id": local_player_id})
                        state = mp_pause_saved_state
                    elif state == "MAIN_MENU":
                        running = False

                if event.key in (pygame.K_SPACE, pygame.K_UP):
                    if state == "SP_PLAYING" and sp_resume_countdown <= 0:
                        sp_bird_vel = FLAP_STRENGTH

                if state in ("MP_PLAYING", "MP_SUDDEN_DEATH"):
                    if is_local_mode:
                        for p in players:
                            if not p.is_bot and event.key == settings.local_keys[p.local_index]:
                                p.bird_velocity = settings.effective_flap_strength()
                    elif event.key in (pygame.K_SPACE, pygame.K_UP):
                        if is_host:
                            me = next((x for x in players if x.player_id == local_player_id), None)
                            if me and not me.paused and me.pause_countdown <= 0:
                                me.bird_velocity = settings.effective_flap_strength()
                        elif lan_client is not None:
                            lan_client.send({"type": "FLAP", "player_id": local_player_id})

            pointer_pos: tuple[int, int] | None = None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if not getattr(event, "touch", False):
                    pointer_pos = screen_to_game(event.pos)
            elif event.type == pygame.FINGERDOWN:
                touch_px = (
                    event.x * display_surface.get_width(),
                    event.y * display_surface.get_height(),
                )
                pointer_pos = screen_to_game(touch_px)

            if pointer_pos is not None:
                pos = pointer_pos

                if state == "MAIN_MENU":
                    if buttons["singleplayer"].clicked(pos):
                        sp_start()
                    elif buttons["multiplayer"].clicked(pos):
                        state = "MP_MENU"
                    elif buttons["exit"].clicked(pos):
                        running = False

                elif state == "MP_MENU":
                    if buttons["lan_host"].clicked(pos):
                        host_config_ui = HostConfigUI(settings, is_local_mode=False)
                        state = "HOST_CONFIG"
                    elif buttons["local_host"].clicked(pos):
                        host_config_ui = HostConfigUI(settings, is_local_mode=True)
                        state = "HOST_CONFIG"
                    elif buttons["join_game"].clicked(pos):
                        join_error = ""
                        join_waiting_approval = False
                        join_color_choices = None
                        state = "JOIN_GAME"
                    elif buttons["mp_back"].clicked(pos):
                        state = "MAIN_MENU"

                elif state == "HOST_CONFIG" and host_config_ui is not None:
                    res = host_config_ui.handle_click(pos)
                    if res == "BACK":
                        state = "MP_MENU"
                    elif res == "CREATE":
                        start_host_lobby(host_config_ui.is_local_mode)

                elif state == "JOIN_GAME":
                    if buttons["join_back"].clicked(pos):
                        cleanup_network()
                        join_waiting_approval = False
                        join_color_choices = None
                        state = "MP_MENU"
                    elif join_color_choices:
                        for r, cname in join_color_buttons:
                            if r.collidepoint(pos) and lan_client is not None:
                                lan_client.send(
                                    {
                                        "type": "SELECT_COLOR",
                                        "color": cname,
                                        "name": join_name.strip(),
                                        "reconnect_token": lan_client.reconnect_token,
                                    }
                                )
                                break
                    elif not join_waiting_approval:
                        name_rect = pygame.Rect(WIDTH // 2 - 200, 230, 400, 48)
                        code_rect = pygame.Rect(WIDTH // 2 - 200, 315, 400, 48)
                        if name_rect.collidepoint(pos):
                            join_active_field = "name"
                        elif code_rect.collidepoint(pos):
                            join_active_field = "code"
                        elif buttons["join_submit"].clicked(pos):
                            ok, cleaned, err = validate_player_name(join_name)
                            if not ok:
                                join_error = err
                            elif len(join_code.strip()) < 6:
                                join_error = "Enter a valid 6-character lobby code."
                            else:
                                join_error = ""
                                found = discover_lobby(join_code.strip())
                                if found is None:
                                    join_error = "Lobby not found on LAN (tip: use CODE@IP if needed)."
                                else:
                                    lan_client = LanClient()
                                    pure_code = join_code.strip().split("@")[0].upper()
                                    ok_conn, conn_err = lan_client.connect(found[0], found[1], pure_code, cleaned)
                                    if not ok_conn:
                                        join_error = conn_err
                                        lan_client = None

                elif state == "LOBBY":
                    if not is_local_mode and buttons["lobby_copy"].clicked(pos):
                        _, msg = copy_text_to_clipboard(lobby_code)
                        set_toast(msg)
                    elif buttons["lobby_leave"].clicked(pos):
                        if is_host and not is_local_mode:
                            perform_host_migration_as_host()
                        else:
                            cleanup_network()
                        state = "MP_MENU"
                    elif is_host:
                        if buttons["lobby_start"].clicked(pos):
                            begin_mp_round()
                        elif buttons["lobby_stop"].clicked(pos):
                            set_toast("Already in lobby.")
                        for r, act, target in lobby_action_hitboxes:
                            if r.collidepoint(pos):
                                if act == "KICK" and lan_server is not None:
                                    lan_server.kick_player(target)
                                    players[:] = [p for p in players if p.player_id != target]
                                    broadcast_lan_state()
                                elif act == "TRUST":
                                    for p in players:
                                        if p.player_id == target:
                                            p.is_trusted = not p.is_trusted
                                        else:
                                            p.is_trusted = False
                                    broadcast_lan_state()
                                elif act == "ACCEPT" and lan_server is not None:
                                    req = next((x for x in pending_requests if x["conn_id"] == target), None)
                                    if req:
                                        pending_requests.remove(req)
                                        used = {p.color for p in players}
                                        choices = pick_three_available_colors(used)
                                        lan_server.send_to_conn(
                                            req["conn_id"],
                                            {
                                                "type": "COLOR_CHOICES",
                                                "colors": choices,
                                                "name": req["name"],
                                                "reconnect_token": req["reconnect_token"],
                                            },
                                        )
                                elif act == "REJECT" and lan_server is not None:
                                    req = next((x for x in pending_requests if x["conn_id"] == target), None)
                                    if req:
                                        pending_requests.remove(req)
                                        lan_server.send_to_conn(
                                            req["conn_id"],
                                            {"type": "JOIN_REJECTED", "reason": "Host rejected your request."},
                                        )

                elif state == "SP_PLAYING" and sp_resume_countdown <= 0:
                    sp_bird_vel = FLAP_STRENGTH

                elif state == "SP_PAUSED":
                    if buttons["pause_resume"].clicked(pos):
                        sp_resume_countdown = 3.0
                        state = "SP_PLAYING"
                    elif buttons["pause_exit"].clicked(pos):
                        state = "MAIN_MENU"

                elif state == "SP_DEATH":
                    if buttons["sp_retry"].clicked(pos):
                        sp_start()
                    elif buttons["sp_home"].clicked(pos):
                        state = "MAIN_MENU"
                    elif buttons["sp_share"].clicked(pos) and sp_results_rect is not None:
                        sub = screen.subsurface(sp_results_rect).copy()
                        _, msg = copy_surface_to_clipboard(sub)
                        set_toast(msg)

                elif state in ("MP_PLAYING", "MP_SUDDEN_DEATH") and not is_local_mode:
                    if is_host:
                        me = next((x for x in players if x.player_id == local_player_id), None)
                        if me and not me.paused and me.pause_countdown <= 0:
                            me.bird_velocity = settings.effective_flap_strength()
                    elif lan_client is not None:
                        lan_client.send({"type": "FLAP", "player_id": local_player_id})

                elif state == "MP_PAUSED":
                    if buttons["pause_resume"].clicked(pos):
                        me = next((p for p in players if p.player_id == local_player_id), None)
                        if me:
                            me.paused = False
                            me.pause_countdown = 3.0
                        if lan_client is not None:
                            lan_client.send({"type": "RESUME", "player_id": local_player_id})
                        state = mp_pause_saved_state
                    elif is_host and buttons["pause_stop"].clicked(pos):
                        for p in players:
                            p.paused = False
                        state = "LOBBY"
                        if lan_server is not None:
                            broadcast_lan_state()
                    elif buttons["pause_exit"].clicked(pos):
                        if is_host and not is_local_mode:
                            perform_host_migration_as_host()
                        else:
                            cleanup_network()
                        state = "MP_MENU"

                elif state == "MP_RESULTS":
                    if buttons["res_leave"].clicked(pos):
                        if is_host and not is_local_mode:
                            perform_host_migration_as_host()
                        else:
                            cleanup_network()
                        state = "MP_MENU"
                    elif buttons["res_share"].clicked(pos) and mp_results_rect is not None:
                        sub = screen.subsurface(mp_results_rect).copy()
                        _, msg = copy_surface_to_clipboard(sub)
                        set_toast(msg)
                    elif buttons["res_rematch"].clicked(pos):
                        if settings.rematch_voting:
                            if is_host:
                                rematch_votes[local_player_id] = True
                                humans = [p for p in players if not p.is_bot and p.connected]
                                yes_c = sum(1 for v in rematch_votes.values() if v)
                                if yes_c > len(humans) / 2:
                                    begin_mp_round()
                                elif lan_server is not None:
                                    broadcast_lan_state()
                            elif lan_client is not None:
                                lan_client.send({"type": "REMATCH_VOTE", "player_id": local_player_id, "vote": True})
                        elif is_host:
                            begin_mp_round()
                    elif settings.rematch_voting and buttons["res_vote_no"].clicked(pos):
                        if is_host:
                            rematch_votes[local_player_id] = False
                            if lan_server is not None:
                                broadcast_lan_state()
                        elif lan_client is not None:
                            lan_client.send({"type": "REMATCH_VOTE", "player_id": local_player_id, "vote": False})

        # ---------------- UPDATE & RENDER ----------------
        if state == "MAIN_MENU":
            menu_time += dt
            draw_main_menu(screen, env, fonts, mouse_pos, dt, menu_time, ground_offset, buttons)

        elif state == "MP_MENU":
            draw_multiplayer_menu(screen, env, fonts, mouse_pos, dt, ground_offset, buttons)

        elif state == "HOST_CONFIG" and host_config_ui is not None:
            host_config_ui.draw(screen, env, fonts, mouse_pos, dt)

        elif state == "JOIN_GAME":
            draw_join_screen(
                screen,
                env,
                fonts,
                mouse_pos,
                dt,
                join_name,
                join_code,
                join_active_field,
                join_error,
                join_waiting_approval,
                join_color_choices,
                buttons,
                join_color_buttons,
            )

        elif state == "LOBBY":
            draw_lobby_screen(
                screen,
                env,
                fonts,
                mouse_pos,
                dt,
                lobby_code,
                is_host,
                is_local_mode,
                players,
                pending_requests,
                buttons,
                lobby_action_hitboxes,
                status_toast,
            )

        elif state == "SP_COUNTDOWN":
            sp_countdown -= dt
            if sp_countdown <= 0:
                state = "SP_PLAYING"
                sp_pipe_timer = 0.0
            env.draw_environment(screen, 0)
            draw_pipes(screen, sp_pipes, BASE_PIPE_GAP)
            env.draw_ground(screen, ground_offset)
            draw_bird(screen, sp_bird_x, sp_bird_y, 0, 0, "Yellow")
            label = "GO!" if sp_countdown <= 0 else str(math.ceil(sp_countdown))
            txt = fonts["title"].render(label, True, WHITE)
            screen.blit(txt, txt.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 50)))

        elif state == "SP_PLAYING":
            env.draw_environment(screen, dt)
            if sp_resume_countdown > 0:
                sp_resume_countdown = max(0.0, sp_resume_countdown - dt)
                draw_pipes(screen, sp_pipes, BASE_PIPE_GAP)
                env.draw_ground(screen, ground_offset)
                draw_bird(screen, sp_bird_x, sp_bird_y, sp_bird_vel, 0, "Yellow")
                cd_txt = fonts["title"].render(str(math.ceil(sp_resume_countdown)), True, WHITE)
                screen.blit(cd_txt, cd_txt.get_rect(center=(WIDTH // 2, HEIGHT // 2)))
            else:
                sp_bird_vel += BASE_GRAVITY * dt
                sp_bird_y += sp_bird_vel * dt
                ground_offset = (ground_offset + BASE_PIPE_SPEED * dt) % 1200.0
                sp_pipe_timer += dt
                if sp_pipe_timer >= BASE_PIPE_INTERVAL:
                    sp_pipe_timer -= BASE_PIPE_INTERVAL
                    sp_pipes.append({"x": WIDTH + 50.0, "gap_y": random.randint(245, 445), "scored": False})
                for p in sp_pipes:
                    p["x"] -= BASE_PIPE_SPEED * dt
                sp_pipes = [p for p in sp_pipes if p["x"] > -PIPE_WIDTH - 30]
                for p in sp_pipes:
                    if not p["scored"] and p["x"] + PIPE_WIDTH < sp_bird_x:
                        p["scored"] = True
                        sp_score += 1
                        sp_best = max(sp_best, sp_score)

                draw_pipes(screen, sp_pipes, BASE_PIPE_GAP)
                env.draw_ground(screen, ground_offset)
                draw_bird(screen, sp_bird_x, sp_bird_y, sp_bird_vel, 0, "Yellow")
                sc_t = fonts["title"].render(str(sp_score), True, WHITE)
                screen.blit(sc_t, sc_t.get_rect(center=(WIDTH // 2, 90)))
                if sp_check_collision():
                    blurred_bg = blur_surface(screen)
                    state = "SP_DEATH"

        elif state == "SP_PAUSED":
            if blurred_bg is None:
                blurred_bg = blur_surface(screen)
            draw_pause_overlay(screen, blurred_bg, fonts, mouse_pos, False, buttons)

        elif state == "SP_DEATH":
            if blurred_bg is None:
                blurred_bg = blur_surface(screen)
            sp_results_rect = draw_singleplayer_death(
                screen, blurred_bg, fonts, mouse_pos, sp_score, sp_best, buttons, status_toast
            )

        elif state == "MP_COUNTDOWN":
            if not is_host:
                client_local_pipes = []
                client_local_pipe_timer = 0.0
                client_local_pipe_index = 0
                client_local_ground = 0.0
            if is_host and match_ctrl is not None:
                mp_countdown -= dt
                if mp_countdown <= 0:
                    match_ctrl.round_start_time = time.perf_counter()
                    state = "MP_PLAYING"
                if lan_server is not None and time.perf_counter() - last_state_broadcast >= 0.05:
                    last_state_broadcast = time.perf_counter()
                    broadcast_lan_state()
            env.draw_environment(screen, 0)
            env.draw_ground(screen, 0)
            label = "GO!" if mp_countdown <= 0 else str(math.ceil(mp_countdown))
            txt = fonts["title"].render(label, True, WHITE)
            screen.blit(txt, txt.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 40)))

        elif state in ("MP_PLAYING", "MP_PAUSED", "MP_SUDDEN_DEATH"):
            if is_host and match_ctrl is not None:
                match_ctrl.step(dt, {})
                if match_ctrl.sudden_death is not None:
                    state = "MP_SUDDEN_DEATH"
                elif match_ctrl.round_ended:
                    blurred_bg = blur_surface(screen)
                    state = "MP_RESULTS"
                if lan_server is not None and time.perf_counter() - last_state_broadcast >= 0.04:
                    last_state_broadcast = time.perf_counter()
                    broadcast_lan_state()

            if state == "MP_SUDDEN_DEATH" and match_ctrl and match_ctrl.sudden_death and match_ctrl.sudden_death.duel_players:
                draw_sudden_death_view(
                    screen,
                    env,
                    fonts,
                    match_ctrl.sudden_death.duel_players,
                    settings,
                    match_ctrl.sudden_death.duel_countdown,
                    dt,
                )
            elif is_local_mode and match_ctrl is not None:
                draw_local_multiplayer_view(
                    screen,
                    env,
                    fonts,
                    players,
                    settings,
                    dt,
                    current_fps,
                    match_ctrl.remaining_time(),
                )
            else:
                me = next((p for p in players if p.player_id == local_player_id), None)
                if not is_host and me is not None and not me.paused and not me.eliminated and me.finished_rank is None and state == "MP_PLAYING":
                    p_spd = settings.effective_pipe_speed()
                    p_int = settings.effective_pipe_interval()
                    client_local_ground = (client_local_ground + p_spd * dt) % 1200.0
                    client_local_pipe_timer += dt
                    while client_local_pipe_timer >= p_int:
                        client_local_pipe_timer -= p_int
                        client_local_pipes.append(
                            {"id": client_local_pipe_index, "x": WIDTH + 50.0, "gap_y": pipe_gap_for_index(client_pipe_seed, client_local_pipe_index)}
                        )
                        client_local_pipe_index += 1
                    for cp in client_local_pipes:
                        cp["x"] -= p_spd * dt
                    client_local_pipes = [cp for cp in client_local_pipes if cp["x"] > -PIPE_WIDTH - 30]

                env.draw_environment(screen, dt)
                if me is not None:
                    shown_pipes = me.pipes if is_host else client_local_pipes
                    shown_ground = me.ground_offset if is_host else client_local_ground
                    draw_pipes(screen, shown_pipes, settings.effective_pipe_gap())
                    env.draw_ground(screen, shown_ground)
                    if not me.eliminated and me.finished_rank is None:
                        draw_bird(screen, me.bird_x, me.bird_y, me.bird_velocity, 0, me.color)
                    sc = fonts["title"].render(str(me.adjusted_score), True, WHITE)
                    screen.blit(sc, sc.get_rect(center=(WIDTH // 2, 90)))
                    draw_lives_hud(screen, fonts, me.lives)
                    if me.finished_rank is not None:
                        fin = fonts["large"].render(f"FINISHED TOP {me.finished_rank}!", True, WHITE)
                        screen.blit(fin, fin.get_rect(center=(WIDTH // 2, HEIGHT // 2)))
                    elif me.eliminated:
                        out = fonts["large"].render("ELIMINATED - SPECTATING", True, (235, 95, 85))
                        screen.blit(out, out.get_rect(center=(WIDTH // 2, HEIGHT // 2)))
                rem = match_ctrl.remaining_time() if match_ctrl else max(0.0, settings.timer_seconds - client_round_elapsed)
                ping_val = None if is_local_mode else (0 if is_host else (lan_client.ping_ms if lan_client else 0))
                draw_perf_hud(screen, fonts, settings, current_fps, ping_val, rem)
                draw_position_bar(screen, fonts, players, local_player_id)

            if state == "MP_PAUSED":
                if blurred_bg is None:
                    blurred_bg = blur_surface(screen)
                draw_pause_overlay(screen, blurred_bg, fonts, mouse_pos, is_host, buttons)

        elif state == "MP_RESULTS":
            if blurred_bg is None:
                blurred_bg = blur_surface(screen)
            ranked = rank_players(players)
            humans = sum(1 for p in players if not p.is_bot and p.connected)
            mp_results_rect = draw_multiplayer_results(
                screen,
                blurred_bg,
                fonts,
                mouse_pos,
                ranked,
                settings,
                rematch_votes,
                humans,
                buttons,
                status_toast,
            )

        if status_toast and state not in ("SP_DEATH", "MP_RESULTS", "LOBBY"):
            t_surf = fonts["small_bold"].render(status_toast, True, WHITE)
            screen.blit(t_surf, t_surf.get_rect(center=(WIDTH // 2, 30)))

        present_frame()

    cleanup_network()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
