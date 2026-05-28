import datetime
import os
import random
import sys
import time

from Entities.monster import Monster
from Entities.player import Player
from Items.item import Item, ItemKind
from Map import fov
from Map.dungeon_level import DungeonLevel
from Map.map_generator import MapGenerator
from Map.tile import TileType
from UI.colors import Color, RESET, ansi_fg
from UI.keyboard import KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_UP, RawTerminal, read_key
from UI.message_log import MessageLog
from UI.renderer import MAP_HEIGHT, MAP_WIDTH, Renderer


FOV_RADIUS = 8
HIGH_SCORE_FILE = "highscores.txt"


class Game:
    def __init__(self):
        self._rng = random.Random()
        self._renderer = Renderer()
        self._log = MessageLog()
        self._player = Player()
        self._levels: dict[int, DungeonLevel] = {}
        self._level: DungeonLevel | None = None
        self._quit = False
        self._boss_spawned = False

    def run(self):
        with RawTerminal():
            sys.stdout.write("\033[2J\033[H")
            sys.stdout.flush()
            self._enter_level(1, from_above=True)
            self._log.add(f"Welcome to the dungeon. Depth {self._player.depth}.", Color.YELLOW)

            while not self._quit and self._player.is_alive:
                fov.compute(self._level, self._player.x, self._player.y, FOV_RADIUS)
                self._renderer.render(self._level, self._player, self._log)

                key = read_key()
                took_turn = self._handle_input(key)
                if took_turn and self._player.is_alive:
                    self._monsters_act()

            if not self._player.is_alive:
                fov.compute(self._level, self._player.x, self._player.y, FOV_RADIUS)
                self._renderer.render(self._level, self._player, self._log)
                self._show_game_over()
            else:
                sys.stdout.write("\033[2J\033[H")
                sys.stdout.flush()

    def _enter_level(self, depth: int, from_above: bool):
        level = self._levels.get(depth)
        if level is None:
            gen = MapGenerator(self._rng)
            level = gen.generate(MAP_WIDTH, MAP_HEIGHT, depth, not self._boss_spawned)
            self._levels[depth] = level
            if any(m.is_boss for m in level.monsters):
                self._boss_spawned = True
                self._log.add("An ominous presence stalks this floor...", Color.DARK_RED)
        self._level = level
        self._player.depth = depth

        if depth > self._player.max_depth:
            self._player.max_depth = depth
            if depth > 1:
                heal = min(5, self._player.max_hp - self._player.hp)
                self._player.hp += heal

        if not from_above:
            spawn = self._level.stairs_down
        elif self._level.has_stairs_up:
            spawn = self._level.stairs_up
        else:
            spawn = self._level.player_spawn

        self._player.x, self._player.y = spawn
        self._player.update_appearance()

    def _handle_input(self, key: str) -> bool:
        if key == "\x1b" or key == "\x03":
            self._quit = True
            return False
        if key == KEY_UP:
            return self._try_move(0, -1)
        if key == KEY_DOWN:
            return self._try_move(0, 1)
        if key == KEY_LEFT:
            return self._try_move(-1, 0)
        if key == KEY_RIGHT:
            return self._try_move(1, 0)
        lower = key.lower() if key else ""
        if lower == "g":
            return self._try_pick_up()
        if lower == "i":
            self._show_inventory()
            return False
        if key == ">":
            return self._try_descend()
        if key == "<":
            return self._try_ascend()
        if lower == "z":
            return self._try_zap()
        if lower == "q":
            self._quit = True
            return False
        return False

    def _try_move(self, dx: int, dy: int) -> bool:
        nx = self._player.x + dx
        ny = self._player.y + dy
        monster = self._level.monster_at(nx, ny)
        if monster is not None:
            self._attack_monster(monster)
            return True
        if not self._level.is_walkable(nx, ny):
            return False

        self._player.x = nx
        self._player.y = ny

        self._try_use_fountain(nx, ny)

        here = self._level.item_at(nx, ny)
        if here is not None:
            self._log.add(f"You see a {here.item.display_name} here. (press g)", Color.CYAN)
        tile_type = self._level.tiles[nx][ny].type
        if tile_type == TileType.STAIRS_DOWN:
            self._log.add("Stairs lead down here. (press >)", Color.YELLOW)
        elif tile_type == TileType.STAIRS_UP:
            self._log.add("Stairs lead up here. (press <)", Color.YELLOW)
        return True

    def _try_use_fountain(self, x: int, y: int):
        if self._level.tiles[x][y].type != TileType.FOUNTAIN:
            return

        weapon = self._player.inventory.equipped_weapon
        if weapon is None:
            self._log.add("A fountain hums with magic, but you have no weapon equipped.", Color.YELLOW)
            return
        if weapon.is_enchanted:
            self._log.add(f"The fountain's power has already blessed your {weapon.display_name}.", Color.DARK_GRAY)
            return

        weapon.is_enchanted = True
        self._player.update_appearance()
        self._log.add(f"Your {weapon.display_name} glows with enchantment!", Color.CYAN)

    def _attack_monster(self, m: Monster):
        weapon = self._player.inventory.equipped_weapon
        if m.is_boss and not (weapon is not None and weapon.is_enchanted):
            self._log.add(f"Your attack glances off the {m.name}. Only enchanted steel can harm it!", Color.YELLOW)
            return

        dmg = max(1, self._player.attack + self._rng.randint(-1, 1))
        m.hp -= dmg
        self._log.add(f"You hit the {m.name} for {dmg}.", Color.WHITE)
        if not m.is_alive:
            self._log.add(f"You kill the {m.name}!", Color.GREEN)
            self._player.kills += 1
            self._level.monsters.remove(m)

    def _try_pick_up(self) -> bool:
        ie = self._level.item_at(self._player.x, self._player.y)
        if ie is None:
            self._log.add("Nothing to pick up.", Color.DARK_GRAY)
            return False
        if not self._player.inventory.add(ie.item):
            self._log.add("Your pack is full.", Color.RED)
            return False
        self._level.items.remove(ie)
        self._log.add(f"You pick up the {ie.item.display_name}.", Color.CYAN)
        return True

    def _show_inventory(self):
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.write(ansi_fg(Color.YELLOW) + "-- INVENTORY --\r\n")
        sys.stdout.write(ansi_fg(Color.GRAY) + "Press a letter to use/equip, or any other key to cancel.\r\n\r\n")
        items = self._player.inventory.items
        if not items:
            sys.stdout.write("  (empty)\r\n")
        else:
            for i, item in enumerate(items):
                letter = chr(ord("a") + i)
                if item.kind == ItemKind.HEALING_POTION:
                    detail = f"heals {item.heal_amount}"
                elif item.kind == ItemKind.WEAPON:
                    detail = f"+{item.attack_bonus} atk"
                elif item.kind == ItemKind.WAND:
                    detail = f"{item.wand_damage} dmg, range {item.wand_range}"
                else:
                    detail = ""
                equipped = ""
                if item is self._player.inventory.equipped_weapon or item is self._player.inventory.equipped_wand:
                    equipped = " (equipped)"
                sys.stdout.write(ansi_fg(item.color) + f"  {letter}) " + ansi_fg(Color.GRAY))
                sys.stdout.write(f"{item.display_name} [{detail}]{equipped}\r\n")
        sys.stdout.write(RESET)
        sys.stdout.flush()
        key = read_key()
        idx = (ord(key) - ord("a")) if len(key) == 1 else -1
        if 0 <= idx < len(items):
            self._use_item(items[idx])
        self._renderer.reset()

    def _use_item(self, item: Item):
        if item.kind == ItemKind.HEALING_POTION:
            healed = min(item.heal_amount, self._player.max_hp - self._player.hp)
            self._player.hp += healed
            if healed > 0:
                self._log.add(f"You drink the {item.display_name}. (+{healed} HP)", Color.GREEN)
            else:
                self._log.add(f"You drink the {item.display_name}. No effect.", Color.GREEN)
            self._player.inventory.remove(item)
            self._player.update_appearance()
        elif item.kind == ItemKind.WEAPON:
            self._player.inventory.equipped_weapon = item
            self._player.update_appearance()
            self._log.add(f"You equip the {item.display_name}.", Color.CYAN)
        elif item.kind == ItemKind.WAND:
            self._player.inventory.equipped_wand = item
            self._log.add(f"You ready the {item.display_name}.", Color.MAGENTA)

    def _try_descend(self) -> bool:
        if self._level.tiles[self._player.x][self._player.y].type != TileType.STAIRS_DOWN:
            self._log.add("No stairs down here.", Color.DARK_GRAY)
            return False
        self._enter_level(self._player.depth + 1, from_above=True)
        self._log.add(f"You descend to depth {self._player.depth}.", Color.YELLOW)
        return True

    def _try_zap(self) -> bool:
        wand = self._player.inventory.equipped_wand
        if wand is None:
            self._log.add("You have no wand readied.", Color.DARK_GRAY)
            return False
        if wand.charges <= 0:
            self._log.add(f"The {wand.name} is spent.", Color.DARK_GRAY)
            return False

        self._log.add("Zap which direction? (arrow keys)", Color.MAGENTA)
        fov.compute(self._level, self._player.x, self._player.y, FOV_RADIUS)
        self._renderer.render(self._level, self._player, self._log)

        key = read_key()
        dx, dy = 0, 0
        if key == KEY_UP:
            dy = -1
        elif key == KEY_DOWN:
            dy = 1
        elif key == KEY_LEFT:
            dx = -1
        elif key == KEY_RIGHT:
            dx = 1
        else:
            self._log.add("You hold the wand. Nothing happens.", Color.DARK_GRAY)
            return False

        self._fire_fireball(wand, dx, dy)
        wand.charges -= 1
        return True

    def _fire_fireball(self, wand: Item, dx: int, dy: int):
        x = self._player.x
        y = self._player.y
        for _ in range(wand.wand_range):
            x += dx
            y += dy
            if not self._level.in_bounds(x, y):
                self._log.add("The fireball flies off into the dark.", Color.DARK_GRAY)
                return
            if not self._level.tiles[x][y].is_walkable:
                self._renderer.draw_transient(x, y, "🔥", Color.RED)
                time.sleep(0.06)
                self._log.add("The fireball bursts against the wall.", Color.RED)
                return

            self._renderer.draw_transient(x, y, "🔥", Color.RED)
            time.sleep(0.04)

            m = self._level.monster_at(x, y)
            if m is not None:
                dmg = wand.wand_damage + self._rng.randint(-1, 1)
                m.hp -= dmg
                self._log.add(f"The fireball hits the {m.name} for {dmg}!", Color.RED)
                if not m.is_alive:
                    self._log.add(f"You burn the {m.name} to ash!", Color.GREEN)
                    self._player.kills += 1
                    self._level.monsters.remove(m)
                return
        self._log.add("The fireball fizzles in the air.", Color.DARK_GRAY)

    def _try_ascend(self) -> bool:
        if self._level.tiles[self._player.x][self._player.y].type != TileType.STAIRS_UP:
            self._log.add("No stairs up here.", Color.DARK_GRAY)
            return False
        if self._player.depth <= 1:
            self._log.add("You cannot leave the dungeon yet.", Color.YELLOW)
            return False
        self._enter_level(self._player.depth - 1, from_above=False)
        self._log.add(f"You ascend to depth {self._player.depth}.", Color.YELLOW)
        return True

    def _monsters_act(self):
        for m in list(self._level.monsters):
            if not m.is_alive:
                continue
            if not self._level.tiles[m.x][m.y].visible:
                continue

            dx = self._player.x - m.x
            dy = self._player.y - m.y

            if abs(dx) + abs(dy) == 1:
                dmg = max(1, m.attack + self._rng.randint(-1, 1))
                self._player.hp -= dmg
                self._log.add(f"The {m.name} hits you for {dmg}.", Color.RED)
                if not self._player.is_alive:
                    self._log.add(f"The {m.name} kills you...", Color.RED)
                    return
                continue

            sx = (dx > 0) - (dx < 0)
            sy = (dy > 0) - (dy < 0)
            prefer_x = abs(dx) >= abs(dy)
            if prefer_x:
                if sx != 0 and self._try_step_monster(m, sx, 0):
                    continue
                if sy != 0:
                    self._try_step_monster(m, 0, sy)
            else:
                if sy != 0 and self._try_step_monster(m, 0, sy):
                    continue
                if sx != 0:
                    self._try_step_monster(m, sx, 0)

    def _try_step_monster(self, m: Monster, dx: int, dy: int) -> bool:
        nx = m.x + dx
        ny = m.y + dy
        if not self._level.is_walkable(nx, ny):
            return False
        if self._level.monster_at(nx, ny) is not None:
            return False
        if nx == self._player.x and ny == self._player.y:
            return False
        m.x = nx
        m.y = ny
        return True

    def _show_game_over(self):
        read_key()
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.write(ansi_fg(Color.RED) + "\r\n")
        sys.stdout.write("    ##############################\r\n")
        sys.stdout.write("    #         GAME OVER          #\r\n")
        sys.stdout.write("    ##############################\r\n")
        sys.stdout.write(ansi_fg(Color.WHITE) + "\r\n")
        sys.stdout.write(f"    You reached depth {self._player.max_depth}.\r\n")
        sys.stdout.write(f"    Slain monsters: {self._player.kills}\r\n")
        sys.stdout.write(f"    Final score:    {self._player.score}\r\n\r\n")

        scores = _load_scores()
        entry = (self._player.score, self._player.max_depth, self._player.kills, datetime.datetime.now())
        scores.append(entry)
        scores.sort(key=lambda s: s[0], reverse=True)
        scores = scores[:10]
        _save_scores(scores)

        sys.stdout.write(ansi_fg(Color.YELLOW) + "    -- HIGH SCORES --\r\n")
        for rank, s in enumerate(scores, start=1):
            is_mine = s[0] == entry[0] and s[3] == entry[3]
            color = Color.CYAN if is_mine else Color.GRAY
            marker = " *" if is_mine else "  "
            sys.stdout.write(ansi_fg(color) + f"   {rank:>2}.{marker}{s[0]:>5}   depth {s[1]:>2}   kills {s[2]:>3}\r\n")
        sys.stdout.write("\r\n" + ansi_fg(Color.GRAY) + "    Press any key to exit.\r\n")
        sys.stdout.write(RESET)
        sys.stdout.flush()
        read_key()


def _load_scores() -> list[tuple[int, int, int, datetime.datetime]]:
    result: list[tuple[int, int, int, datetime.datetime]] = []
    if not os.path.exists(HIGH_SCORE_FILE):
        return result
    with open(HIGH_SCORE_FILE, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("|")
            if len(parts) != 4:
                continue
            try:
                s = int(parts[0])
                d = int(parts[1])
                k = int(parts[2])
                dt = datetime.datetime.fromisoformat(parts[3])
            except ValueError:
                continue
            result.append((s, d, k, dt))
    return result


def _save_scores(scores: list[tuple[int, int, int, datetime.datetime]]):
    with open(HIGH_SCORE_FILE, "w", encoding="utf-8") as f:
        for s in scores:
            f.write(f"{s[0]}|{s[1]}|{s[2]}|{s[3].isoformat()}\n")
