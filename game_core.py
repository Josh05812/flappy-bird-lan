"""Shared gameplay simulation, bots, rankings, win conditions, and 1v1 sudden death."""

from __future__ import annotations

from dataclasses import dataclass, field
import random
import time

from settings import (
    GROUND_Y,
    PIPE_WIDTH,
    WIDTH,
    LobbySettings,
)


@dataclass
class PlayerState:
    """Represents a human or bot participant in a multiplayer lobby/match."""

    player_id: str
    name: str
    color: str
    is_host: bool = False
    is_bot: bool = False
    bot_difficulty: str = "Pro"
    is_trusted: bool = False
    connected: bool = True
    local_index: int = 0
    ping_ms: int = 0

    # Gameplay state
    bird_x: float = 310.0
    bird_y: float = 320.0
    bird_velocity: float = 0.0
    lives: int | None = 3
    earned_score: int = 0
    join_penalty: int = 0
    finished_rank: int | None = None
    eliminated: bool = False
    paused: bool = False
    pause_countdown: float = 0.0
    invuln_timer: float = 0.0

    # Per-player pipes and scrolling
    pipes: list[dict] = field(default_factory=list)
    pipe_timer: float = 0.0
    pipe_index: int = 0
    ground_offset: float = 0.0
    glitched_pipes: set[int] = field(default_factory=set)

    # Bot internal cooldown
    bot_cooldown: float = 0.0
    bot_error_offset: float = 0.0

    @property
    def adjusted_score(self) -> int:
        return self.earned_score + self.join_penalty

    def reset_for_round(self, lives: int | None, keep_penalty: bool = False) -> None:
        self.bird_x = 310.0
        self.bird_y = 320.0
        self.bird_velocity = 0.0
        self.lives = lives
        self.earned_score = 0
        if not keep_penalty:
            self.join_penalty = 0
        self.finished_rank = None
        self.eliminated = False
        self.paused = False
        self.pause_countdown = 0.0
        self.invuln_timer = 0.0
        self.pipes = []
        self.pipe_timer = 0.0
        self.pipe_index = 0
        self.ground_offset = 0.0
        self.glitched_pipes = set()
        self.bot_cooldown = 0.0
        self.bot_error_offset = 0.0

    def to_summary_dict(self) -> dict:
        return {
            "player_id": self.player_id,
            "name": self.name,
            "color": self.color,
            "is_host": self.is_host,
            "is_bot": self.is_bot,
            "bot_difficulty": self.bot_difficulty,
            "is_trusted": self.is_trusted,
            "connected": self.connected,
            "ping_ms": self.ping_ms,
            "bird_y": round(self.bird_y, 1),
            "bird_velocity": round(self.bird_velocity, 1),
            "lives": self.lives,
            "earned_score": self.earned_score,
            "join_penalty": self.join_penalty,
            "adjusted_score": self.adjusted_score,
            "finished_rank": self.finished_rank,
            "eliminated": self.eliminated,
            "paused": self.paused,
        }


def pipe_gap_for_index(seed: int, index: int) -> int:
    """Deterministic pipe gap Y for a given seed and pipe index."""
    rng = random.Random(seed * 10007 + index * 7919)
    return rng.randint(245, 445)


def step_bot_ai(player: PlayerState, settings: LobbySettings, dt: float, rng: random.Random) -> bool:
    """Return True if the bot should flap this frame."""
    if not player.is_bot or player.eliminated or player.finished_rank is not None or player.paused:
        return False

    player.bot_cooldown = max(0.0, player.bot_cooldown - dt)
    if player.bot_cooldown > 0:
        return False

    # Find next upcoming pipe ahead of bird
    next_pipe = None
    for pipe in player.pipes:
        if pipe["x"] + PIPE_WIDTH >= player.bird_x - 20:
            next_pipe = pipe
            break

    target_y = 330.0 if next_pipe is None else float(next_pipe["gap_y"])
    diff = player.bot_difficulty

    if diff == "Noob":
        if rng.random() < 0.04:
            player.bot_error_offset = rng.uniform(-95.0, 95.0)
        target_y += player.bot_error_offset + 25.0
        if player.bird_y > target_y and player.bird_velocity > -40:
            player.bot_cooldown = rng.uniform(0.16, 0.34)
            return rng.random() < 0.78
        return False

    if diff == "Pro":
        if rng.random() < 0.02:
            player.bot_error_offset = rng.uniform(-32.0, 32.0)
        target_y += player.bot_error_offset + 12.0
        if player.bird_y > target_y and player.bird_velocity > -60:
            player.bot_cooldown = rng.uniform(0.11, 0.19)
            return True
        return False

    if diff == "Hacker":
        target_y += 8.0
        if player.bird_y > target_y and player.bird_velocity > -90:
            player.bot_cooldown = 0.09
            return True
        return False

    # God: laser-accurate centering
    target_y += 6.0
    if player.bird_y > target_y and player.bird_velocity > -110:
        player.bot_cooldown = 0.075
        return True
    return False


def step_player_simulation(
    player: PlayerState,
    settings: LobbySettings,
    dt: float,
    pipe_seed: int,
    rng: random.Random,
    flap_requested: bool = False,
    allow_score_limit: bool = True,
) -> dict:
    """Advance one player's physics, pipes, collisions, and scoring for dt seconds."""
    events = {"scored": False, "lost_life": False, "eliminated": False, "finished": False}

    if player.eliminated or player.finished_rank is not None:
        return events

    if player.paused:
        return events

    if player.pause_countdown > 0:
        player.pause_countdown = max(0.0, player.pause_countdown - dt)
        return events

    if player.invuln_timer > 0:
        player.invuln_timer = max(0.0, player.invuln_timer - dt)

    # Bot decision
    if player.is_bot and step_bot_ai(player, settings, dt, rng):
        flap_requested = True

    if flap_requested:
        player.bird_velocity = settings.effective_flap_strength()

    # Physics
    player.bird_velocity += settings.effective_gravity() * dt
    player.bird_y += player.bird_velocity * dt

    pipe_speed = settings.effective_pipe_speed()
    pipe_gap = settings.effective_pipe_gap()
    pipe_interval = settings.effective_pipe_interval()

    player.ground_offset = (player.ground_offset + pipe_speed * dt) % 1200.0

    # Spawn pipes deterministically using pipe_seed + player.pipe_index
    player.pipe_timer += dt
    while player.pipe_timer >= pipe_interval:
        player.pipe_timer -= pipe_interval
        gap_y = pipe_gap_for_index(pipe_seed, player.pipe_index)
        player.pipes.append(
            {
                "id": player.pipe_index,
                "x": WIDTH + 50.0,
                "gap_y": gap_y,
                "scored": False,
            }
        )
        player.pipe_index += 1

    for pipe in player.pipes:
        pipe["x"] -= pipe_speed * dt

    player.pipes = [p for p in player.pipes if p["x"] > -PIPE_WIDTH - 30]

    # Scoring
    for pipe in player.pipes:
        if not pipe["scored"] and pipe["x"] + PIPE_WIDTH < player.bird_x:
            pipe["scored"] = True
            player.earned_score += 1
            events["scored"] = True
            if (
                allow_score_limit
                and settings.win_condition == "First to Finish"
                and settings.score_limit is not None
                and player.adjusted_score >= settings.score_limit
            ):
                events["finished"] = True
                return events

    # Collision check
    if player.invuln_timer <= 0:
        hit, hit_pipe_id = _check_player_collision(player, pipe_gap)
        if hit:
            # God bot cannot die from pipes/ground/ceiling
            if player.is_bot and player.bot_difficulty == "God":
                player.bird_y = max(60.0, min(float(GROUND_Y - 50), player.bird_y))
                player.bird_velocity = min(0.0, player.bird_velocity)
                return events

            # Hacker bot has 1/100 chance to glitch through a pipe collision
            if (
                player.is_bot
                and player.bot_difficulty == "Hacker"
                and hit_pipe_id is not None
                and hit_pipe_id not in player.glitched_pipes
                and rng.random() < 0.01
            ):
                player.glitched_pipes.add(hit_pipe_id)
                return events

            if player.lives is None:
                # Infinite lives: brief invulnerability and reset position
                player.invuln_timer = 1.2
                player.bird_y = 320.0
                player.bird_velocity = 0.0
                events["lost_life"] = True
            else:
                player.lives -= 1
                events["lost_life"] = True
                if player.lives <= 0:
                    player.lives = 0
                    player.eliminated = True
                    events["eliminated"] = True
                else:
                    player.invuln_timer = 1.2
                    player.bird_y = 320.0
                    player.bird_velocity = 0.0

    return events


def _check_player_collision(player: PlayerState, pipe_gap: int) -> tuple[bool, int | None]:
    import pygame

    bird_rect = pygame.Rect(round(player.bird_x - 20), round(player.bird_y - 15), 41, 31)
    if bird_rect.bottom >= GROUND_Y or bird_rect.top <= 0:
        return True, None

    for pipe in player.pipes:
        pid = pipe["id"]
        if pid in player.glitched_pipes:
            continue
        x = round(pipe["x"])
        gap_y = pipe["gap_y"]
        top_rect = pygame.Rect(x - 5, 0, PIPE_WIDTH + 10, gap_y - pipe_gap // 2)
        bottom_rect = pygame.Rect(x - 5, gap_y + pipe_gap // 2, PIPE_WIDTH + 10, GROUND_Y)
        if bird_rect.colliderect(top_rect) or bird_rect.colliderect(bottom_rect):
            return True, pid

    return False, None


def rank_players(players: list[PlayerState]) -> list[PlayerState]:
    """Sort players by finishing rank first, then adjusted score descending."""

    def sort_key(p: PlayerState) -> tuple[int, int, int, str]:
        if p.finished_rank is not None:
            return (0, p.finished_rank, -p.adjusted_score, p.name)
        if not p.eliminated:
            return (1, 0, -p.adjusted_score, p.name)
        return (2, 0, -p.adjusted_score, p.name)

    return sorted(players, key=sort_key)


class SuddenDeathManager:
    """Manages sequential 1v1 sudden-death knockout duels for tied winners."""

    def __init__(self, tied_players: list[PlayerState], settings: LobbySettings) -> None:
        self.queue: list[PlayerState] = list(tied_players)
        self.settings = settings
        self.duel_players: tuple[PlayerState, PlayerState] | None = None
        self.winner: PlayerState | None = None
        self.pipe_seed: int = random.randint(1, 999999)
        self.duel_countdown: float = 3.0
        self.start_next_duel()

    def start_next_duel(self) -> None:
        if len(self.queue) == 1:
            self.winner = self.queue[0]
            self.duel_players = None
            return
        p1 = self.queue.pop(0)
        p2 = self.queue.pop(0)
        p1.reset_for_round(lives=1, keep_penalty=True)
        p2.reset_for_round(lives=1, keep_penalty=True)
        self.pipe_seed = random.randint(1, 999999)
        self.duel_countdown = 3.0
        self.duel_players = (p1, p2)

    def step(
        self,
        dt: float,
        rng: random.Random,
        flaps: dict[str, bool],
    ) -> None:
        if self.winner is not None or self.duel_players is None:
            return

        if self.duel_countdown > 0:
            self.duel_countdown = max(0.0, self.duel_countdown - dt)
            return

        p1, p2 = self.duel_players
        step_player_simulation(
            p1, self.settings, dt, self.pipe_seed, rng, flaps.get(p1.player_id, False), allow_score_limit=False
        )
        step_player_simulation(
            p2, self.settings, dt, self.pipe_seed, rng, flaps.get(p2.player_id, False), allow_score_limit=False
        )

        if p1.eliminated and p2.eliminated:
            # Simultaneous elimination: restart this duel
            p1.reset_for_round(lives=1, keep_penalty=True)
            p2.reset_for_round(lives=1, keep_penalty=True)
            self.pipe_seed = random.randint(1, 999999)
            self.duel_countdown = 2.0
        elif p1.eliminated:
            self.queue.insert(0, p2)
            self.start_next_duel()
        elif p2.eliminated:
            self.queue.insert(0, p1)
            self.start_next_duel()


class MatchController:
    """Authoritative round lifecycle, timer, win condition, and tie resolution."""

    def __init__(self, settings: LobbySettings, players: list[PlayerState]) -> None:
        self.settings = settings
        self.players = players
        self.pipe_seed = random.randint(1, 999999)
        self.next_finish_rank = 1
        self.round_start_time = time.perf_counter()
        self.round_elapsed = 0.0
        self.round_ended = False
        self.sudden_death: SuddenDeathManager | None = None
        self.rng = random.Random()

    def start_round(self) -> None:
        self.pipe_seed = random.randint(1, 999999)
        self.next_finish_rank = 1
        self.round_start_time = time.perf_counter()
        self.round_elapsed = 0.0
        self.round_ended = False
        self.sudden_death = None
        for p in self.players:
            p.reset_for_round(self.settings.lives, keep_penalty=False)

    def remaining_time(self) -> float:
        return max(0.0, float(self.settings.timer_seconds) - self.round_elapsed)

    def step(self, dt: float, flaps: dict[str, bool]) -> None:
        if self.round_ended:
            return

        if self.sudden_death is not None:
            self.sudden_death.step(dt, self.rng, flaps)
            if self.sudden_death.winner is not None:
                # Promote sudden-death winner to TOP 1
                self.sudden_death.winner.finished_rank = 0
                self.round_ended = True
            return

        self.round_elapsed = time.perf_counter() - self.round_start_time

        for p in self.players:
            events = step_player_simulation(
                p,
                self.settings,
                dt,
                self.pipe_seed,
                self.rng,
                flaps.get(p.player_id, False),
                allow_score_limit=True,
            )
            if events["finished"] and p.finished_rank is None:
                p.finished_rank = self.next_finish_rank
                self.next_finish_rank += 1

        self._check_round_end()

    def _check_round_end(self) -> None:
        if self.round_elapsed >= self.settings.timer_seconds:
            self._finish_or_tiebreak()
            return

        active = [p for p in self.players if not p.eliminated and p.finished_rank is None]
        finished = [p for p in self.players if p.finished_rank is not None]

        if self.settings.win_condition == "First to Finish":
            req = min(self.settings.minimum_finishers, len(self.players))
            if len(finished) >= req or len(active) == 0:
                self._finish_or_tiebreak()
        elif self.settings.win_condition == "Last Alive":
            alive = [p for p in self.players if not p.eliminated]
            if len(self.players) > 1 and len(alive) <= 1:
                self._finish_or_tiebreak()
            elif len(self.players) == 1 and len(alive) == 0:
                self._finish_or_tiebreak()
        elif self.settings.win_condition == "Highest Score":
            if len(active) == 0:
                self._finish_or_tiebreak()

    def _finish_or_tiebreak(self) -> None:
        ranked = rank_players(self.players)
        if len(ranked) >= 2:
            top = ranked[0]
            # Tie if no one finished via First-to-Finish rank (or top two share same rank & score)
            tied = [
                p
                for p in ranked
                if p.finished_rank == top.finished_rank and p.adjusted_score == top.adjusted_score
            ]
            if len(tied) >= 2 and top.finished_rank is None:
                self.sudden_death = SuddenDeathManager(tied, self.settings)
                return
        self.round_ended = True
